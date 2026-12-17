# Menus

## Implementation status

Menu setup, restaurant assignments, and item management are implemented with SQLite persistence.

## Requirements

- A menu can be created and later assigned to one or more restaurants. Each restaurant can use multiple menus.
- A menu stays assigned while an in-progress order or unpaid bill at that restaurant contains an item from it. Removed order lines, abandoned orders, and settled bills allow unassignment.
- A menu has a name and can have a brand. Updates to a shared menu apply at every restaurant that uses it. A detail changed on the menu, such as the name or a portion price, replaces what any restaurant changed in that same detail; a restaurant's other changes and its item states stay. CSV imports follow the same rule when applied to all restaurants; an import can also be applied to chosen restaurants, the default menu only, or both.

### Items per restaurant

- A restaurant can change an item's name, category, description, image, and portion prices for itself. Other restaurants keep the menu's values. The menu's portion labels stay as the menu sets them, but a restaurant can add portions only it sells (such as a Quarter); menu changes keep those, and leaving one out of the restaurant's prices stops selling it there. A value equal to the menu's is not kept, so the restaurant follows the menu for it again. A changed price applies to orders placed after the change; saved order lines keep the price they were added at.
- Each item has a state at each restaurant: **available**, **out of stock**, or **discontinued**. Out-of-stock items stay listed in that restaurant's billing with a label and cannot be ordered there. Discontinued items are hidden from that restaurant's billing and refused in its orders. The other restaurants and the menu are unchanged.
- Admins can add an item for all restaurants on the menu, with each restaurant's own prices, or only for chosen ones (the others get it as discontinued; with none chosen it is on the default menu only), and can edit or discontinue an item at several chosen restaurants at once; each such change applies to all chosen restaurants or none.
- Admins edit items per restaurant and set any state. Captains can mark items at their restaurants out of stock and back in stock, but cannot discontinue them or see discontinued items.
- A restaurant's changes, or discontinuing an item there, wait until no in-progress order or unpaid bill at that restaurant contains the item. Marking an item out of stock or available is always allowed.
- Removing an item from the menu removes it at every restaurant. Removing a portion from an item removes the restaurant prices for that portion. Unassigning a menu from a restaurant removes that restaurant's changes and states for the menu's items.
- Each item has a name, a category such as Sandwiches, and a price for each portion. An item can also have an image and description.
- An item belongs to at most one menu at a time. Unassigning an item keeps it available for reuse under the same ID.
- An item can be edited, moved, or discontinued once no in-progress order or unpaid bill uses it at any location. Removed order lines and abandoned or settled orders allow changes.
- Discontinuing an item hides it from ordering at every location using its menu. Restore brings back the same item ID. Adding an identical item creates a new ID.

### Item photos

- Admins can upload a photo or provide a hosted image URL in the item editor or through CSV import. Item cards use the saved image for the selected menu or restaurant and show a placeholder when the item has no image.
- The app ships without sample photos or a photo credits page. The [item photo Gherkin scenarios](../frontend/tests/menu-item-photos.feature) run with `npm test` in `frontend`.

## Data model

| Table | Columns | Notes |
| :--- | :--- | :--- |
| `menus` | `id` (PK), `name`, `brand` (optional) | Menus can be shared across locations. |
| `restaurant_menus` | `restaurant_id` (FK to `restaurants.id`), `menu_id` (FK to `menus.id`) | The pair is the primary key. Menus owns the assignment and references the [Restaurants feature](restaurants.md). |
| `menu_items` | `id` (PK), `menu_id` (nullable FK to `menus.id`), `name`, `category`, `image_url` (optional), `description` (optional), `prices` (JSON), `is_discontinued` | Each portion label maps to a price in nonnegative whole paise. Discontinued items keep their original IDs and menu assignments. `in_default` is false once the item is taken off the default menu: restaurants that had it keep their state for it, and a restaurant assigned the menu later gets it as discontinued. Startup adds the column with `1` for existing items. |
| `restaurant_item_prices` | `restaurant_id` (FK to `restaurants.id`), `menu_item_id` (FK to `menu_items.id`), `portion`, `price_paise` | The three key columns form the primary key. A row exists only for a portion the restaurant sells at a price different from the menu price. The table is created at startup. |
| `restaurant_menu_items` | `restaurant_id` (FK to `restaurants.id`), `menu_item_id` (FK to `menu_items.id`), `name`, `category`, `description`, `image_url` (all nullable), `status` | The pair is the primary key. A null field uses the menu's value; an empty description or image URL means none at this restaurant. `status` is `available`, `out_of_stock`, or `discontinued`. A row exists only while the restaurant differs from the menu. The table is created at startup, and startup moves rows from an earlier `restaurant_unsold_items` table in as discontinued. |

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
- `list_restaurant_menu_items(restaurant_id, include_discontinued=False) -> list[RestaurantMenuItem]`
- `add_menu_item(menu_id, item, only_at=None) -> MenuItem`
- `set_restaurant_item(restaurant_id, item_id, values) -> RestaurantMenuItem`
- `set_restaurant_items(restaurant_ids, item_id, values) -> list[RestaurantMenuItem]`
- `set_item_status(restaurant_id, item_id, status, can_see_discontinued) -> RestaurantMenuItem`
- `set_item_statuses(restaurant_ids, item_id, status, can_see_discontinued) -> list[RestaurantMenuItem]`

## FastAPI endpoints

| Endpoint | Behavior |
| :--- | :--- |
| `GET /menus` | List every menu. Admin only. |
| `POST /menus` | Create a menu with a name and optional brand. Leading and trailing whitespace is removed from both fields before saving. Returns `201` with the menu. |
| `PATCH /menus/{menu_id}` | Rename a shared menu with a nonblank `name`. Returns `200` with the menu. |
| `DELETE /menus/{menu_id}` | Remove a menu from the catalog and every restaurant that serves it, keeping past order items. Returns `204`, or `409` while an in-progress order or unpaid bill uses it. |
| `POST /restaurants/{restaurant_id}/menus/{menu_id}` | Assign an existing menu to a restaurant. Returns `204` for the first assignment and retries. An unknown restaurant or menu returns `404`. |
| `DELETE /restaurants/{restaurant_id}/menus/{menu_id}` | Unassign a menu. Returns `409` and keeps the assignment if an in-progress order or an unpaid bill with a balance at that restaurant contains a non-removed item from the menu. Returns `204` after removing the assignment or when it is already absent. An unknown restaurant or menu returns `404`. |
| `GET /restaurants/{restaurant_id}/menus` | List menus assigned to the restaurant. An existing restaurant with zero assignments returns an empty list. An unknown restaurant returns `404`. |
| `GET /restaurants/{restaurant_id}/menu-items` | List the restaurant's items from all its menus, ordered by menu, as the restaurant sells them. Each item adds `menu_name`, `status`, `menu_values` (the item as its menu has it), `customized` (the fields this restaurant changed), and `price_overrides`. Out-of-stock items are included. Admins can pass `include_discontinued=true` to include items discontinued at this restaurant. Available to admins and to captains allocated to the restaurant. An unknown restaurant returns `404`. |
| `PUT /restaurants/{restaurant_id}/menu-items/{item_id}` | Set the item as this restaurant sells it: `name`, `category`, optional `description` and `image_url`, and `prices` using the menu's portion labels. Portions left out use the menu price. Values equal to the menu's follow the menu. Returns `200` with the item. A portion the menu lacks is added at this restaurant only; leaving out such a portion stops selling it here. An item not on a menu served at the restaurant returns `404` ("Airport does not serve this item"). A change while the item is on an in-progress order or unpaid bill at that restaurant returns `409` naming the restaurant. Admin only. |
| `PUT /restaurants/{restaurant_id}/menu-items/{item_id}/status` | Set `{"status": "available" \| "out_of_stock" \| "discontinued"}` at this restaurant. Returns `200` with the item. Captains allocated to the restaurant can set `available` and `out_of_stock`; `discontinued` returns `403` for them, and an item discontinued there returns `404`. Discontinuing while the item is on an in-progress order or unpaid bill at that restaurant returns `409`. |
| `POST /menus/{menu_id}/items` | Add an item with a name, category, and portion prices, plus an optional image URL and description. Pass `only_at` with restaurant IDs to sell it only there; the menu's other restaurants get it as discontinued, and IDs of restaurants not serving the menu return `422`. Returns `201` with the item. An empty `only_at` adds the item to the default menu only, discontinued at every restaurant. Pass `restaurant_prices` (`{"<restaurant_id>": {"<portion>": "<rupees>"}}`) to give restaurants serving the menu their own prices. |
| `PUT /menu-items/{item_id}/restaurants` | Like `PUT /restaurants/{restaurant_id}/menu-items/{item_id}`, for every restaurant in `restaurant_ids`, all or nothing. Returns `200` with the item at each restaurant. Admin only. |
| `PUT /menu-items/{item_id}/restaurants/status` | Set `status` at every restaurant in `restaurant_ids`, all or nothing. Returns `200` with the item at each restaurant. Admin only. Pass `in_default: false` to also take the item off the default menu, or `true` to put it back; `restaurant_ids` may then be empty. |
| `GET /menus/{menu_id}` | Return the menu with its active assigned items and their portion prices. Admins can pass `include_discontinued=true` to include discontinued items. |
| `POST /menus/{menu_id}/items/batch` | Add and replace many items on one menu in a single transaction. The body is `{"items": [...]}` with 1 to 1000 entries. An entry without `id` creates an item; an entry with the `id` of an item on this menu replaces that item's name, category, image URL, description, and prices. A new entry is skipped when this menu, after the replacements, or an earlier new entry already has an item with the same name and category, ignoring case and extra spaces. Returns `200` with `created` and `updated` counts, the indexes of `skipped` entries, and the saved items in request order. If any entry is invalid, nothing is saved and the API returns `422` with one error per bad entry, located at `["body", "items", <index>, ...]`. An `id` that is unknown, belongs to another menu or is unassigned, or appears twice in the batch is invalid. An unknown menu returns `404`. Optional `restaurant_ids` applies the entries only at those restaurants serving the menu (others return `422`), and new items are discontinued at the menu's other restaurants. With `restaurant_ids`, `update_default` (default `true`) also changes the menu, while the restaurants not listed keep selling the items as before; `update_default: false` leaves the menu unchanged and gives the listed restaurants the entries' values as their own, so the entries must use the menu's portions (a `422` located at `prices` otherwise). An empty `restaurant_ids` with `update_default: true` changes only the menu; with `false` it returns `422`. |
| `PATCH /menu-items/{item_id}` | Update the supplied fields. Set `is_discontinued` to `true` to discontinue an item or `false` to restore it. Send `menu_id: null` to unassign an item or an existing menu ID to assign it. Sending `prices` replaces the full portion price map. Returns `200` with the item. `in_default` puts the item back on (or takes it off) the default menu without changing what restaurants sell. `restaurant_prices` sets the listed restaurants' own prices after the other changes: each listed restaurant's prices become exactly the given ones, a portion left out sells at the menu price there, and a restaurant not serving the menu returns `404`. |

The API uses decimal rupee strings in the `prices` map, for example `{"Half": "99.50", "Full": "175.00"}`. It returns prices with two decimal places. Each item needs at least one price. Blank and negative amounts and amounts with more than two decimal places return `422`. Zero is valid. Prices must fit in a signed 64-bit paise amount.

Labels are trimmed, internal runs of whitespace become a single space, and a blank label becomes `standard`. Label comparisons ignore case. Repeated JSON price keys and labels that are equal after normalization return `422`. Unknown menus or items return `404`.

Individual and batch requests return `409` when they change an item used by an in-progress order or an unpaid bill. A rejected batch saves none of its changes. Batch imports match active items only. Restore a discontinued item before editing it through a batch.
