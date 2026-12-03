# orders.md

## Requirements

- Billing starts once the menu and the restaurant ID are set up.
- The in-restaurant manager handles billing.
- Order types: dine-in, taken against a table, and takeaway, not tied to a table. Subscriptions are a separate category (see subscriptions.md).
- Customers can order items from the menu. Each [menu item](menus.md) is priced by the selected portion.
- Items can be added to or removed from an order after it is placed, and every change must be recorded with a reason.
- Taxes and service charge are yet to be confirmed.

## Out of scope for now

- Bill cancellation and refunds.

## Open questions

- Do orders need to reach the kitchen, with a status such as preparing or served?
- Should tables show as free or occupied, and can bills be split or tables merged?
