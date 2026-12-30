# Orders

## Requirements

- Billing starts once the menu and the restaurant ID are set up.
- Takeaway and dine-in orders use the same order workflow. Every order gets an invoice number from an increasing sequence shared by both order types at its restaurant location. A takeaway order belongs to a restaurant; a dine-in order also belongs to a table. The invoice number is assigned when the order starts and remains its reference after checkout. [Subscriptions](subscriptions.md) have their own workflow.
- Customers can order items from the restaurant's assigned menus, except items discontinued or out of stock at that restaurant. Adding an out-of-stock item returns `409`. Each [menu item](menus.md) is priced by the selected portion.
- Customer name, phone number, and email are independently optional. Empty and whitespace-only values are treated as absent.
- Captains can place and manage orders at restaurants allocated to them, including adding, editing, or clearing customer details, adding items, changing quantities, and removing items. Adding an item requires no comment. Removal comments are optional.
- Taxes and service charge are yet to be confirmed.
- Packaging charges are optional for both dine-in and takeaway bills. Delivery charges are optional for takeaway bills only; dine-in never shows a delivery field. Blank fields mean zero charges.

## Order lifecycle

Placing an order saves it and its items in the database with status `in_progress`. Captains can edit customer details, items, and the promo code while the order is in progress. Captains must give a nonblank reason to mark an order `abandoned` before checkout. The system records the user and time, and the reason cannot be changed afterward. The abandoned order keeps its items, order ID, invoice number, and (for dine-in) table number for reference. Finalizing the bill changes the order status to `checked_out` and locks order and promo edits. See [checkout and payment](checkout-and-payment.md) for bill finalization.

## Takeaway screen

From a location's **Tables** page, choose **Takeaway order**. Starting a takeaway order opens it in the order editor. **Find order** opens either order type by invoice number at the selected location. While an order is in progress, staff can add or remove items, change quantities, update customer details, apply or clear a promo code, or abandon the order with a reason. Staff can finalize the bill and record payment from the same screen.

## Order summary

Before finalizing an order, staff can choose **Additional charges** to save or clear optional charges. The summary and printed bill show each nonzero charge separately. Charges remain editable while the order is in progress and are locked at checkout. See [charge scenarios](../frontend/tests/bill-charges.feature) and [checkout rules](checkout-and-payment.md#optional-delivery-and-packaging-charges).

The **Order summary** combines saved entries with the same menu item, portion, and saved unit price. For example, two Half sandwiches saved first and one saved later appear as one row with a quantity of three. Different portions and saved unit prices appear on separate rows. Receipts use the same grouping for dine-in and takeaway orders.

On an open order, **Manage entries** expands a summary row with multiple saved entries. Staff can select an individual entry to change its quantity or remove it. The summary refreshes after either action. A row with a single saved entry shows those controls directly.

[Order summary scenarios](../frontend/tests/order-summary.feature)

## Orders view

Choose **Orders** in the left navigation to see orders from **All locations** you can access, newest first. Each order shows its location alongside its invoice number. Select a single location to view its orders in descending invoice order. Choose **All orders**, **Dine-in**, or **Takeaway** to filter by order type. Use **Status** to show **In progress**, **Awaiting payment**, **Settled**, or **Abandoned** orders. **Settled** includes paid orders and orders with a zero balance at checkout. **Checked out (all)** includes both **Settled** and **Awaiting payment**. Select an invoice to open that exact order, even if its table has since been reused. **Back to orders** restores the location and both filters. Captains can only view orders at their assigned locations.

Admins see **Accounting** in the same navigation slot. It opens **Invoices and expenses**, and admins can choose **Order history** there to see orders of any status with the existing type and status filters. See [accounting and UPI references](checkout-and-payment.md#accounting).

## Dine-in tables

- Each location uses its configured tables for new orders and transfers. Custom names appear in the table grid, billing, receipts, transfer options, and order history. See [restaurant table management](restaurants.md).
- Each table can have one active order. An order is active while in progress or while its finalized bill has a balance and a payment has yet to be recorded. Abandonment, payment, and zero-balance checkout release the table.
- Occupied tables are protected from removal. The grid also shows occupied tables that were removed under the previous count rules until their orders close.
- Captains can transfer an in-progress order to an available table at the same location. The order keeps its ID, items, customer details, and promo code. The source table becomes available when the transfer is saved.
- The order editor keeps menu selections in a draft until staff choose **Start order** or **Add items**. Either action sends the full draft in one request. If an addition fails, the order is unchanged and the editor keeps the full draft.

## Data model

| Table | Columns | Constraints |
| --- | --- | --- |
| `orders` | `id`, `restaurant_id`, `type`, `status`, `invoice_number`, `table_number`, `customer_name`, `customer_phone`, `customer_email`, `promo_code`, `packaging_charge`, `delivery_charge`, `abandonment_reason`, `created_at` | `id` is the primary key. `restaurant_id` references `restaurants.id`. Every order has an invoice number unique within its location. A `takeaway` order has a `null` table number. A `dine_in` order has a positive table number. The pair `(restaurant_id, invoice_number)` is unique and `(restaurant_id, table_number)` is indexed. Status is `in_progress`, `abandoned`, or `checked_out`. Customer name, phone, and email are nullable. The optional `promo_code` references `promo_codes.code`. Charges are decimal rupee strings defaulting to `0.00`; dine-in delivery is zero. |
| `order_items` | `id`, `order_id`, `menu_item_id`, `portion`, `quantity`, `unit_price_paise`, `comment`, `removed`, `removal_comment` | `id` is the primary key. `order_id` references `orders.id` and `menu_item_id` references `menu_items.id`. Quantity is positive. The unit price records the restaurant's price in whole paise when the line was added: its own price when it has one, otherwise the menu price. Comments on additions and removals are nullable. Removed lines are kept so their comments are preserved. |
| `restaurant_invoice_counters` | `restaurant_id`, `last_invoice_number` | `restaurant_id` is the primary key and references `restaurants.id`. The sequence is shared by dine-in and takeaway orders at that location. The counter and new order are saved in the same transaction. |

The existing restaurant IDs identify the locations. New order tables are created alongside the existing restaurant and menu tables. The stored unit price records what was used during order entry.

## Order numbers

The database order ID is unique across locations. Each restaurant location issues invoice numbers starting at `1`, keyed by its restaurant ID. Dine-in and takeaway orders consume numbers from the same sequence. Captains can look up orders at their allocated locations by invoice number. Numbers increase per location; gaps are allowed. Once issued, a number stays with its order, including orders that are abandoned.

The startup migration replaces the old `pickup_number` column with `invoice_number` and assigns invoice numbers to all saved orders in creation order per location. It preserves existing orders and their lines, then continues each location's sequence from its highest assigned number.

## FastAPI endpoints

| Endpoint | Behavior |
| --- | --- |
| `POST /restaurants/{restaurant_id}/orders` | Save a takeaway order with one or more lines and optional customer details. Each line supplies `menu_item_id`, `portion`, and `quantity`. Returns `201` with the order ID and invoice number. |
| `GET /restaurants/{restaurant_id}/orders` | List saved orders at the location in descending invoice order, including history. Filter by `order_type` (`dine_in` or `takeaway`), `order_status` (`in_progress`, `awaiting_payment`, `settled`, `abandoned`, or `checked_out`), or both. Returns `orders` and `has_more`. Use `page` (default 1) and `limit` (default 50, maximum 100) to browse older orders. |
| `GET /orders` | List saved orders across the signed-in user's accessible locations, newest first. Uses the same filters and paging as the location endpoint, with one page across all matching locations. |
| `GET /restaurants/{restaurant_id}/orders/{invoice_number}` | View the saved order of either type at the selected restaurant location by invoice number. Returns `404` if that location has no order with the number. |
| `POST /restaurants/{restaurant_id}/tables/{table_number}/orders` | Save a dine-in order with the same request body as takeaway. Returns `201` with the order ID, invoice number, and table number. An occupied table returns `409` and an unconfigured table number returns `422`. |
| `GET /restaurants/{restaurant_id}/tables/{table_number}/orders/current` | Retrieve the active order for the table. Returns `404` when there is no active order. |
| `GET /restaurants/{restaurant_id}/tables/orders/current` | List occupied tables at the location with the order ID, status, item count, and subtotal for each table. |
| `GET /orders/{order_id}` | Retrieve the saved order by its primary key, including its invoice number, status, and current items. The frontend can use the `id` returned by order creation, invoice lookup, or table lookup. |
| `GET /orders/{order_id}/billing` | Read an order's subtotal, discount, amount due, settlement state, and payment if recorded. |
| `GET /orders/{order_id}/menu-item-names` | Look up names by menu item ID for the order's current lines, including discontinued items. Requires access to the order. |
| `PATCH /orders/{order_id}` | Update the supplied `customer_name`, `customer_phone`, or `customer_email` fields on an in-progress order. Use `null` or blank text to clear a field. Omitted fields keep their saved values. Returns `204` with an empty body. |
| `PATCH /orders/{order_id}/table` | Move an in-progress dine-in order to the supplied `table_number` at the same restaurant. Returns `204`, `409` for an occupied destination or an order that cannot be transferred, and `422` for an invalid table number. |
| `POST /orders/{order_id}/items` | Add a line to an in-progress order. Accepts an optional `comment`. Returns `201` with the new line. |
| `POST /orders/{order_id}/items/batch` | Add a nonempty `items` array to an in-progress order in one transaction. Each entry supplies `menu_item_id`, `portion`, and `quantity`. Returns `201` with the created lines and their IDs in request order. |
| `PATCH /orders/{order_id}/items/{line_id}` | Set the saved line's `quantity` to a positive integer. Returns `200` with the updated line and its saved unit price. |
| `POST /orders/{order_id}/items/{line_id}/remove` | Remove a line from an in-progress order. Accepts an optional body with `comment`. Returns `204`. |
| `POST /orders/{order_id}/abandon` | Mark an in-progress order abandoned, recording the signed-in user and server time. Requires a nonblank `reason` and returns `204`. Already-abandoned orders return `409`. Order lookups return the saved `abandonment_reason`. |
| `PUT /orders/{order_id}/promo-code` | Apply, replace, or remove a promo code on an in-progress order. Returns a preview of the discount and amount due. |
| `PUT /orders/{order_id}/charges` | Replace optional `packaging_charge` and `delivery_charge` using nonnegative decimal rupee strings. Omitted charges default to zero. Delivery must be zero for dine-in. Returns the updated bill amounts; only in-progress orders can change charges. |
| `POST /orders/{order_id}/checkout` | Finalize the bill, promo discount, and charges. Requires the item subtotal as `order_total` and, when a promo or nonzero charges are applied, `amount_due`. A retry with matching amounts returns the saved bill. |

The server sets `type` from the order creation route and includes it in order responses.

Order line responses show `unit_price` as a decimal rupee string with two decimal places. Unknown restaurants, orders, or order lines return `404`. An unavailable menu item or portion returns `422`. Customer-detail and item edits on an abandoned or checked-out order return `409`. Abandoning a checked-out order returns `409`.

## Batch additions to an open order

Each quantity is the number of units to add. A repeated order for the same menu item and portion is saved on a separate line with its own ID and saved unit price.

```http
POST /orders/42/items/batch
```

```json
{
  "items": [
    { "menu_item_id": 18, "portion": "Half", "quantity": 1 },
    { "menu_item_id": 18, "portion": "Full", "quantity": 1 }
  ]
}
```

The editor refreshes the order and bill after the request. `GET /orders/{order_id}` returns the individual active lines, including any earlier additions. Staff can retry or correct the full draft if the save fails.

[Gherkin scenarios](../frontend/tests/order-item-updates.feature)

## Menu item changes

An in-progress order or unpaid bill blocks changes and removal for the menu items it still references. Paying or abandoning an order, settling a zero balance, or removing a line releases that reference and keeps the saved line for order history. See [Menus](menus.md) for the authoring rules.

## Out of scope for now

- Bill cancellation and refunds.

## Open questions

- Do orders need to reach the kitchen, with a status such as preparing or served?
- Should the frontend show table occupancy at a glance, and can bills be split or tables merged?
