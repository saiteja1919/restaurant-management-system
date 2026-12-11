# Menus

## Implementation status

Menu setup, restaurant assignments, and item management are implemented with SQLite persistence.

## Requirements

- A menu can be created and later assigned to one or more restaurants. Each restaurant can use multiple menus.
- A menu stays assigned while an in-progress order or unpaid bill at that restaurant contains an item from it. Removed order lines, abandoned orders, and settled bills allow unassignment.
- A menu has a name and can have a brand. Updates to a shared menu apply to all locations that use it.
- Each item has a name, a category such as Sandwiches, and a price for each portion. An item can also have an image and description.
- An item belongs to at most one menu at a time. Unassigning an item keeps it available for reuse under the same ID.
- An item can be edited, moved, or discontinued once no in-progress order or unpaid bill uses it at any location. Removed order lines and abandoned or settled orders allow changes.
- Discontinuing an item hides it from ordering at every location using its menu. Restore brings back the same item ID. Adding an identical item creates a new ID.

## Data model

| Table | Columns | Notes |
| :--- | :--- | :--- |
| `menus` | `id` (PK), `name`, `brand` (optional) | Menus can be shared across locations. |
| `restaurant_menus` | `restaurant_id` (FK to `restaurants.id`), `menu_id` (FK to `menus.id`) | The pair is the primary key. Menus owns the assignment and references the [Restaurants feature](restaurants.md). |
| `menu_items` | `id` (PK), `menu_id` (nullable FK to `menus.id`), `name`, `category`, `image_url` (optional), `description` (optional), `prices` (JSON), `is_discontinued` | Each portion label maps to a price in nonnegative whole paise. Discontinued items keep their original IDs and menu assignments. |

## Repository

`MenuRepository` owns menus, menu items, and restaurant assignments.

- `create_menu(name, brand=None) -> Menu`
- `assign_menu_to_restaurant(restaurant_id, menu_id) -> None`
- `unassign_menu_from_restaurant(restaurant_id, menu_id) -> None`
- `list_menus_by_restaurant(restaurant_id) -> list[Menu]`
- `add_menu_item(menu_id, item) -> MenuItem`
- `get_menu_with_items(menu_id) -> MenuWithItems`
- `update_menu_item(item_id, changes) -> MenuItem`
- `save_menu_items(menu_id, entries) -> MenuItemBatchResult`

## FastAPI endpoints

| Endpoint | Behavior |
| :--- | :--- |
| `GET /menus` | List every menu. Admin only. |
| `POST /menus` | Create a menu with a name and optional brand. Leading and trailing whitespace is removed from both fields before saving. Returns `201` with the menu. |
| `POST /restaurants/{restaurant_id}/menus/{menu_id}` | Assign an existing menu to a restaurant. Returns `204` for the first assignment and retries. An unknown restaurant or menu returns `404`. |
| `DELETE /restaurants/{restaurant_id}/menus/{menu_id}` | Unassign a menu. Returns `409` and keeps the assignment if an in-progress order or an unpaid bill with a balance at that restaurant contains a non-removed item from the menu. Returns `204` after removing the assignment or when it is already absent. An unknown restaurant or menu returns `404`. |
| `GET /restaurants/{restaurant_id}/menus` | List menus assigned to the restaurant. An existing restaurant with zero assignments returns an empty list. An unknown restaurant returns `404`. |
| `POST /menus/{menu_id}/items` | Add an item with a name, category, and portion prices, plus an optional image URL and description. Returns `201` with the item. |
| `GET /menus/{menu_id}` | Return the menu with its active assigned items and their portion prices. Admins can pass `include_discontinued=true` to include discontinued items. |
| `POST /menus/{menu_id}/items/batch` | Add and replace many items on one menu in a single transaction. The body is `{"items": [...]}` with 1 to 1000 entries. An entry without `id` creates an item; an entry with the `id` of an item on this menu replaces that item's name, category, image URL, description, and prices. A new entry is skipped when this menu, after the replacements, or an earlier new entry already has an item with the same name and category, ignoring case and extra spaces. Returns `200` with `created` and `updated` counts, the indexes of `skipped` entries, and the saved items in request order. If any entry is invalid, nothing is saved and the API returns `422` with one error per bad entry, located at `["body", "items", <index>, ...]`. An `id` that is unknown, belongs to another menu or is unassigned, or appears twice in the batch is invalid. An unknown menu returns `404`. |
| `PATCH /menu-items/{item_id}` | Update the supplied fields. Set `is_discontinued` to `true` to discontinue an item or `false` to restore it. Send `menu_id: null` to unassign an item or an existing menu ID to assign it. Sending `prices` replaces the full portion price map. Returns `200` with the item. |

The API uses decimal rupee strings in the `prices` map, for example `{"Half": "99.50", "Full": "175.00"}`. It returns prices with two decimal places. Each item needs at least one price. Blank and negative amounts and amounts with more than two decimal places return `422`. Zero is valid. Prices must fit in a signed 64-bit paise amount.

Labels are trimmed, internal runs of whitespace become a single space, and a blank label becomes `standard`. Label comparisons ignore case. Repeated JSON price keys and labels that are equal after normalization return `422`. Unknown menus or items return `404`.

Individual and batch requests return `409` when they change an item used by an in-progress order or an unpaid bill. A rejected batch saves none of its changes. Batch imports match active items only. Restore a discontinued item before editing it through a batch.
