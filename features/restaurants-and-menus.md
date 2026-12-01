# restaurants-and-menus.md

## Implementation status

Restaurant setup is implemented with SQLite persistence.

- `POST /restaurants` creates a restaurant from `name`, `location`, and `table_count`. It returns `201` with the generated restaurant ID.
- Registration requires nonblank strings for `name` and `location`. Missing, blank, or non-string values return `422`.
- `GET /restaurants` lists saved restaurants. `GET /restaurants/{restaurant_id}` returns one restaurant or `404` for an unknown ID.
- `table_count` is a whole number from zero through SQLite's maximum signed integer. The API returns `422` for invalid counts. The database also enforces a nonnegative count.

The menu schema and endpoints below are planned and pending schema review.

## Requirements

- The owner / main admin can own multiple restaurants at different locations.
- Each restaurant has a restaurant ID, and the system tracks how many tables it has.
- A restaurant can have multiple menus, and each menu belongs to a category or brand.
- The same menu can be shared across multiple restaurants.
- Menus can vary between locations.
- Each item can be ordered in different portion sizes, each with its own price (see orders.md).

## Data model (Tables)

| Table | Columns | Notes |
| :--- | :--- | :--- |
| `restaurants` | `id` (PK), `name`, `location`, `table_count` | Each restaurant location and its table count (`>= 0`) |
| `menus` | `id` (PK), `name`, `category_or_brand` | Reusable menus (not tied to a single restaurant) |
| `restaurant_menus` | `restaurant_id` (FK -> `restaurants.id`), `menu_id` (FK -> `menus.id`) | Composite PK; enables many-to-many sharing of menus across restaurants |
| `menu_items` | `id` (PK), `menu_id` (FK -> `menus.id`), `name` | Items belonging to a menu |
| `item_portions` | `id` (PK), `menu_item_id` (FK -> `menu_items.id`), `portion_name`, `price` (`Decimal`) | Customizable portion sizes per item, each with its own explicit price |

## Exposed functionalities

### Repository interface (`RestaurantMenuRepository`)
All DB access stays behind this interface; no raw SQL is exposed to services or API handlers.

- `create_restaurant(name, location, table_count) -> Restaurant`
- `get_restaurant(restaurant_id) -> Restaurant | None`
- `list_restaurants() -> list[Restaurant]`
- `create_menu(name, category_or_brand) -> Menu`
- `assign_menu_to_restaurant(restaurant_id, menu_id) -> None`
- `list_menus_by_restaurant(restaurant_id) -> list[Menu]`
- `add_menu_item(menu_id, name, portions) -> MenuItem`
- `get_menu_with_items(menu_id) -> MenuWithItems | None`

### FastAPI endpoints (REST/JSON)
- `POST /restaurants` — create a restaurant
- `GET /restaurants` — list restaurants
- `GET /restaurants/{restaurant_id}` — get restaurant details
- `POST /menus` — create a menu under a category/brand
- `POST /restaurants/{restaurant_id}/menus/{menu_id}` — assign an existing menu to a restaurant
- `GET /restaurants/{restaurant_id}/menus` — list menus assigned to a restaurant
- `POST /menus/{menu_id}/items` — add an item with customizable portion sizes and explicit prices
- `GET /menus/{menu_id}` — get a menu with all items and portion prices

## Open questions

- Should managers only see their own restaurant?
- Should the owner get reports, such as daily sales per restaurant or per brand?
