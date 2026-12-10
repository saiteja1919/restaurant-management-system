# Orders

## Requirements

- Billing starts once the menu and the restaurant ID are set up.
- Takeaway and dine-in orders use the same order workflow. A takeaway order belongs to a restaurant and has a pickup number. A dine-in order belongs to a table at a restaurant. [Subscriptions](subscriptions.md) have their own workflow.
- Customers can order items from the restaurant's assigned menus. Each [menu item](menus.md) is priced by the selected portion.
- Customer name, phone number, and email are independently optional. Empty and whitespace-only values are treated as absent.
- Captains can place and manage orders at restaurants allocated to them, including adding, editing, or clearing customer details, adding items, changing quantities, and removing items. Adding an item requires no comment. Removal comments are optional.
- Taxes and service charge are yet to be confirmed.

## Order lifecycle

Placing an order saves it and its items in the database with status `in_progress`. Captains can edit customer details, items, and the promo code while the order is in progress. Captains must give a nonblank reason to mark an order `abandoned` before checkout and can revise the reason afterward. The abandoned order keeps its items, order ID, and pickup or table number for reference. Finalizing the bill changes the order status to `checked_out` and locks order and promo edits. Only in-progress orders can block a menu price change. See [checkout and payment](checkout-and-payment.md) for bill finalization.

## Dine-in tables

- Each location uses table numbers from `1` through its configured `table_count` for new orders and transfers.
- Each table can have one active order. An order is active while in progress or while its finalized bill has a balance and a payment has yet to be recorded. Abandonment, payment, and zero-balance checkout release the table.
- If the table count is reduced, the grid still shows any occupied table until its order closes.
- Captains can transfer an in-progress order to an available table at the same location. The order keeps its ID, items, customer details, and promo code. The source table becomes available when the transfer is saved.
- The table screen keeps menu selections in a draft until staff choose **Start order** or **Add items**. Starting an order saves the full draft in one request. Adding items to an existing order saves each line separately and keeps the remaining draft if a line fails.

## Data model

| Table | Columns | Constraints |
| --- | --- | --- |
| `orders` | `id`, `restaurant_id`, `type`, `status`, `pickup_number`, `table_number`, `customer_name`, `customer_phone`, `customer_email`, `promo_code`, `abandonment_reason`, `created_at` | `id` is the primary key. `restaurant_id` references `restaurants.id`. Type and lookup fields are checked together. A `takeaway` order has a pickup number and a `null` table number. A `dine_in` order has a positive table number and a `null` pickup number. The pair `(restaurant_id, pickup_number)` is unique and `(restaurant_id, table_number)` is indexed. Status is `in_progress`, `abandoned`, or `checked_out`. Customer name, phone, and email are nullable. The optional `promo_code` references `promo_codes.code`. |
| `order_items` | `id`, `order_id`, `menu_item_id`, `portion`, `quantity`, `unit_price_paise`, `comment`, `removed`, `removal_comment` | `id` is the primary key. `order_id` references `orders.id` and `menu_item_id` references `menu_items.id`. Quantity is positive. The unit price records the menu price in whole paise when the line was added. Comments on additions and removals are nullable. Removed lines are kept so their comments are preserved. |
| `restaurant_pickup_counters` | `restaurant_id`, `last_pickup_number` | `restaurant_id` is the primary key and references `restaurants.id`. The counter and new order are saved in the same transaction. |

The existing restaurant IDs identify the locations. New order tables are created alongside the existing restaurant and menu tables. The stored unit price records what was used during order entry. The owners' decision on repricing in-progress orders and the rules for the final bill are still open.

## Order numbers

The order ID is unique across the database. Each restaurant location issues its own pickup tokens starting at `1`, keyed by its restaurant ID. Captains view orders at their allocated locations using pickup numbers. Each token is higher than the previous token issued at that location. Gaps are allowed. Once issued, a token stays with its order, including orders that are abandoned.

## FastAPI endpoints

| Endpoint | Behavior |
| --- | --- |
| `POST /restaurants/{restaurant_id}/orders` | Save a takeaway order with one or more lines and optional customer details. Each line supplies `menu_item_id`, `portion`, and `quantity`. Returns `201` with the order ID and pickup number. |
| `GET /restaurants/{restaurant_id}/orders/{pickup_number}` | View the saved order at the selected restaurant location by its pickup number. Returns `404` if that location has no order with the number. |
| `POST /restaurants/{restaurant_id}/tables/{table_number}/orders` | Save a dine-in order with the same request body as takeaway. Returns `201` with the order ID and table number. An occupied table returns `409` and an out-of-range table number returns `422`. |
| `GET /restaurants/{restaurant_id}/tables/{table_number}/orders/current` | Retrieve the active order for the table. Returns `404` when there is no active order. |
| `GET /restaurants/{restaurant_id}/tables/orders/current` | List occupied tables at the location with the order ID, status, item count, and subtotal for each table. |
| `GET /orders/{order_id}` | Retrieve the saved order by its primary key, including its status and current items. The frontend can use the `id` returned by order creation, pickup lookup, or table lookup. |
| `GET /orders/{order_id}/billing` | Read a dine-in order's subtotal, discount, amount due, settlement state, and payment if recorded. |
| `PATCH /orders/{order_id}` | Update the supplied `customer_name`, `customer_phone`, or `customer_email` fields on an in-progress order. Use `null` or blank text to clear a field. Omitted fields keep their saved values. Returns `204` with an empty body. |
| `PATCH /orders/{order_id}/table` | Move an in-progress dine-in order to the supplied `table_number` at the same restaurant. Returns `204`, `409` for an occupied destination or an order that cannot be transferred, and `422` for an invalid table number. |
| `POST /orders/{order_id}/items` | Add a line to an in-progress order. Accepts an optional `comment`. Returns `201` with the new line. |
| `PATCH /orders/{order_id}/items/{line_id}` | Set the saved line's `quantity` to a positive integer. Returns `200` with the updated line and its saved unit price. |
| `POST /orders/{order_id}/items/{line_id}/remove` | Remove a line from an in-progress order. Accepts an optional body with `comment`. Returns `204`. |
| `POST /orders/{order_id}/abandon` | Mark an in-progress order abandoned or replace the reason on an already-abandoned order. Requires a nonblank `reason` and returns `204`. Order lookups return the latest saved `abandonment_reason`. |
| `PUT /orders/{order_id}/promo-code` | Apply, replace, or remove a promo code on an in-progress order. Returns a preview of the discount and amount due. |
| `POST /orders/{order_id}/checkout` | Finalize the bill and its promo discount. Requires the pre-discount `order_total` and, when a promo is applied, `amount_due`. A retry with matching amounts returns the saved bill. |

The server sets `type` from the order creation route and includes it in order responses.

Order line responses show `unit_price` as a decimal rupee string with two decimal places. Unknown restaurants, orders, or order lines return `404`. An unavailable menu item or portion returns `422`. Customer-detail and item edits on an abandoned or checked-out order return `409`. Abandoning a checked-out order returns `409`.

## Temporary rule for menu price changes

Until owners decide how price changes should affect orders in progress, reject a menu update with `409 Conflict` if it changes or removes a portion price used by an in-progress order. The rule applies to individual and batch menu item updates, including changes to shared menus. A rejected batch saves none of its changes. Allowed price updates appear in the menu immediately.

## Out of scope for now

- Bill cancellation and refunds.

## Open questions

- Ask owners what should happen when a portion price changes while an order using that portion is in progress. If an order was placed at ₹99.50 and the owner wants to change the menu price to ₹110.00 before payment, should the order keep ₹99.50, move to ₹110.00 with captain confirmation, or should the price change wait until the order is complete?
- Do orders need to reach the kitchen, with a status such as preparing or served?
- Should the frontend show table occupancy at a glance, and can bills be split or tables merged?
