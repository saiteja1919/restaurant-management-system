# Menus

## Implementation status

Menu creation, restaurant assignment, and listing assigned menus are implemented with SQLite persistence. Item management is planned for internal billing.

## Requirements

- A menu can be created and later assigned to one or more restaurants. Each restaurant can use multiple menus.
- A menu has a name and can have a brand. Updates to a shared menu apply to all locations that use it.
- Each item has a name, a category such as Sandwiches, and one price. An item can also have an image and description.

## Data model

| Table | Columns | Notes |
| :--- | :--- | :--- |
| `menus` | `id` (PK), `name`, `brand` (optional) | Menus can be shared across locations. |
| `restaurant_menus` | `restaurant_id` (FK to `restaurants.id`), `menu_id` (FK to `menus.id`) | The pair is the primary key. Menus owns the assignment and references the [Restaurants feature](restaurants.md). |
| `menu_items` | `id` (PK), `menu_id` (FK to `menus.id`), `name`, `category`, `image_url` (optional), `description` (optional), `price_minor` | Store the item price as nonnegative whole paise. |

## Repository

`MenuRepository` owns menu data and restaurant assignments.

- `create_menu(name, brand=None) -> Menu`
- `assign_menu_to_restaurant(restaurant_id, menu_id) -> None`
- `list_menus_by_restaurant(restaurant_id) -> list[Menu]`
- Planned `add_menu_item(menu_id, name, category, price_minor, image_url=None, description=None) -> MenuItem`
- Planned `get_menu_with_items(menu_id) -> MenuWithItems | None`

## FastAPI endpoints

| Endpoint | Behavior |
| :--- | :--- |
| `POST /menus` | Create a menu with a name and optional brand. Leading and trailing whitespace is removed from both fields before saving. Returns `201` with the menu. |
| `POST /restaurants/{restaurant_id}/menus/{menu_id}` | Assign an existing menu to a restaurant. Returns `204` for the first assignment and retries. An unknown restaurant or menu returns `404`. |
| `GET /restaurants/{restaurant_id}/menus` | List menus assigned to the restaurant. An existing restaurant with zero assignments returns an empty list. An unknown restaurant returns `404`. |
| `POST /menus/{menu_id}/items` | Planned. Add an item with a name, category, and price, plus an optional image URL and description. |
| `GET /menus/{menu_id}` | Planned. Return the menu with its items and their prices. |

The menu item API uses a decimal string in rupees for `price`, such as `"199.00"`.
