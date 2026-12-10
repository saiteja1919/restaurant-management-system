# Restaurants

## Implementation status

Restaurant setup is implemented with SQLite persistence.

- `POST /restaurants` creates a restaurant from `name`, `location`, and `table_count`. It returns `201` with the generated restaurant ID.
- Registration requires nonblank strings for `name` and `location`. Missing, blank, or non-string values return `422`.
- Leading and trailing whitespace is removed from `name` and `location` before saving.
- `GET /restaurants` lists saved restaurants. `GET /restaurants/{restaurant_id}` returns one restaurant or `404` for an unknown ID.
- Admins can replace a restaurant's name, location, and table count with `PUT /restaurants/{restaurant_id}`. Unknown IDs return `404`.
- `table_count` is a whole number from zero through SQLite's maximum signed integer. The API returns `422` for invalid counts. The database also enforces a nonnegative count.

## Requirements

- The owner / main admin can own multiple restaurants at different locations.
- Each restaurant has a restaurant ID, and the system tracks how many tables it has.

The [Menus feature](menus.md) owns menu assignments and uses restaurant IDs to link menus to locations.

## Data model (Tables)

| Table | Columns | Notes |
| :--- | :--- | :--- |
| `restaurants` | `id` (PK), `name`, `location`, `table_count` | Each restaurant location and its table count (`>= 0`) |

## Exposed functionalities

### Repository

`RestaurantMenuRepository` currently provides these restaurant operations.

- `create_restaurant(name, location, table_count) -> Restaurant`
- `update_restaurant(restaurant_id, name, location, table_count) -> Restaurant | None`
- `get_restaurant(restaurant_id) -> Restaurant | None`
- `list_restaurants() -> list[Restaurant]`

### FastAPI endpoints (REST/JSON)
- `POST /restaurants` — create a restaurant
- `GET /restaurants` — list restaurants
- `GET /restaurants/{restaurant_id}` — get restaurant details
- `PUT /restaurants/{restaurant_id}` — replace restaurant details

## Open questions

- Should the owner get reports, such as daily sales per restaurant or per brand?
