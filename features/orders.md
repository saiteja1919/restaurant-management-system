# Orders

## Requirements

- Billing starts once the menu and the restaurant ID are set up.
- The first release covers takeaway orders. A takeaway order belongs to a restaurant and is placed without a table. Dine-in and [subscriptions](subscriptions.md) are separate workflows.
- Customers can order items from the restaurant's assigned menus. Each [menu item](menus.md) is priced by the selected portion.
- A takeaway order requires a customer name. A name containing only whitespace is blank. Phone number and email are independently optional.
- Staff can add or remove items after placing a takeaway order. Comments on those changes are optional.
- Taxes and service charge are yet to be confirmed.

## Order lifecycle

Placing a takeaway order saves it and its items in the database with status `in_progress`. Later edits update that saved order. If the customer leaves before checkout, staff can mark the order `abandoned`. The abandoned order keeps its items, order ID, and pickup token for reference. Only in-progress orders can be edited or block a menu price change. Checkout and payment will define their own steps later.

## Data model

| Table | Columns | Constraints |
| --- | --- | --- |
| `orders` | `id`, `restaurant_id`, `type`, `status`, `pickup_number`, `customer_name`, `customer_phone`, `customer_email`, `created_at` | `id` is the primary key. `restaurant_id` references `restaurants.id`. `type` is `takeaway` in the first release. `status` is `in_progress` or `abandoned`. The customer name is required. Phone and email are nullable. The pair `(restaurant_id, pickup_number)` is unique. |
| `order_items` | `id`, `order_id`, `menu_item_id`, `portion`, `quantity`, `unit_price_paise`, `comment`, `removed`, `removal_comment` | `id` is the primary key. `order_id` references `orders.id` and `menu_item_id` references `menu_items.id`. Quantity is positive. The unit price records the menu price in whole paise when the line was added. Comments on additions and removals are nullable. Removed lines are kept so their comments are preserved. |
| `restaurant_pickup_counters` | `restaurant_id`, `last_pickup_number` | `restaurant_id` is the primary key and references `restaurants.id`. The counter and new order are saved in the same transaction. |

The existing restaurant IDs identify the locations. New order tables are created alongside the existing restaurant and menu tables. The stored unit price records what was used during order entry. The owners' decision on repricing in-progress orders and the rules for the final bill are still open.

## Order numbers

The order ID is unique across the database. Each restaurant location issues its own pickup tokens starting at `1`, keyed by its restaurant ID. Staff view an order at their location using its pickup number. Each token is higher than the previous token issued at that location. Gaps are allowed. Once issued, a token stays with its order, including orders that are abandoned.

## FastAPI endpoints

| Endpoint | Behavior |
| --- | --- |
| `POST /restaurants/{restaurant_id}/orders` | Save a takeaway order with a customer name and one or more lines. Each line supplies `menu_item_id`, `portion`, and `quantity`. Returns `201` with the order and its pickup number. |
| `GET /restaurants/{restaurant_id}/orders/{pickup_number}` | View the saved order at the selected restaurant location by its pickup number. Returns `404` if that location has no order with the number. |
| `GET /orders/{order_id}` | Retrieve the saved order by its internal order ID, including its status and current items. |
| `POST /orders/{order_id}/items` | Add a line to an in-progress order. Accepts an optional `comment`. Returns `201` with the new line. |
| `POST /orders/{order_id}/items/{line_id}/remove` | Remove a line from an in-progress order. Accepts an optional body with `comment`. Returns `204`. |
| `POST /orders/{order_id}/abandon` | Mark the order abandoned. Returns `204`, including on retries. |

Order line responses show `unit_price` as a decimal rupee string with two decimal places. Unknown restaurants, orders, or order lines return `404`. An unavailable menu item or portion returns `422`. Item edits on an abandoned order return `409`.

## Temporary rule for menu price changes

Until owners decide how price changes should affect orders in progress, reject a menu update with `409 Conflict` if it changes or removes a portion price used by an in-progress order. The rule applies to individual and batch menu item updates, including changes to shared menus. A rejected batch saves none of its changes. Allowed price updates appear in the menu immediately.

## Out of scope for now

- Bill cancellation and refunds.

## Open questions

- Ask owners what should happen when a portion price changes while an order using that portion is in progress. If an order was placed at ₹99.50 and the owner wants to change the menu price to ₹110.00 before payment, should the order keep ₹99.50, move to ₹110.00 with staff confirmation, or should the price change wait until the order is complete?
- Do orders need to reach the kitchen, with a status such as preparing or served?
- Should tables show as free or occupied, and can bills be split or tables merged?
