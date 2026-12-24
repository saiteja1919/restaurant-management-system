# Restaurants

## Implementation status

Restaurant setup is implemented with SQLite persistence.

- `POST /restaurants` creates a restaurant from `name`, `location`, and `table_count`. It returns `201` with the generated restaurant ID.
- Registration requires nonblank strings for `name` and `location`. Missing, blank, or non-string values return `422`.
- Leading and trailing whitespace is removed from `name` and `location` before saving.
- `GET /restaurants` lists active restaurants. `GET /restaurants/{restaurant_id}` returns one active restaurant or `404`. Both routes accept `include_archived=true` for order history.
- Admins can replace a restaurant's name, location, and table count with `PUT /restaurants/{restaurant_id}`. To reduce the count, send the table numbers to remove in `remove_tables`. The API defaults to removing the highest-numbered free tables when this field is omitted. Occupied tables cannot be removed and conflicting selections return `409`. Unknown restaurants return `404`.
- Admins can delete a restaurant with `DELETE /restaurants/{restaurant_id}`. This archives the location, removes its menu assignments, and keeps past orders and invoices. An in-progress order or unpaid bill blocks deletion with `409`.
- `table_count` is a whole number from zero through SQLite's maximum signed integer. The API returns `422` for invalid counts. The database also enforces a nonnegative count.

## Requirements

- The owner / main admin can own multiple restaurants at different locations.
- Each restaurant has a restaurant ID, and the system tracks how many tables it has.
- On **Tables & billing**, admins can rename or delete individual tables. A blank name restores the default **Table N** label. Deleting a free table reduces the count by one.
- When lowering **Number of tables** in restaurant settings, the form preselects the highest-numbered free tables. Admins can change the selection before saving.

The [Menus feature](menus.md) owns menu assignments and uses restaurant IDs to link menus to locations.

The proposed [branch attendance feature](attendance.md) uses existing restaurant IDs for branch rosters and daily punch logs.

## Data model (Tables)

| Table | Columns | Notes |
| :--- | :--- | :--- |
| `restaurants` | `id` (PK), `name`, `location`, `table_count` | Each restaurant location and its table count (`>= 0`) |
| `restaurant_table_layouts` | `restaurant_id` (PK), `ranges`, `last_table_number` | Stores configured table number ranges after a count change. Added tables receive new numbers. |
| `restaurant_table_names` | `restaurant_id`, `table_number`, `name` | Custom labels keyed by restaurant and table number. Names are retained for past orders when a table is deleted. |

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
- `GET /restaurants/{restaurant_id}/tables` — list configured table number ranges and custom names for an accessible restaurant
- `PATCH /restaurants/{restaurant_id}/tables/{table_number}` — save a name, or send `{"name": null}` to reset it
- `DELETE /restaurants/{restaurant_id}/tables/{table_number}` — remove a free table and reduce the table count

## Open questions

- Should the owner get reports, such as daily sales per restaurant or per brand?
