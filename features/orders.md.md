# orders.md

## Requirements

- Billing starts once the menu and the restaurant ID are set up.
- The in-restaurant manager handles billing.
- Order types: dine-in, taken against a table, and takeaway, not tied to a table. Subscriptions are a separate category (see subscriptions.md).
- Customers browse the menu and can order any item in different portions.
- Portion sizes are flexible and customizable, and each size has its own price; prices do not scale automatically.
- Items can be added to or removed from an order after it is placed, and every change must be recorded with a reason.
- Taxes and service charge are yet to be confirmed.

## Out of scope for now

- Bill cancellation and refunds.

## Open questions

- Do orders need to reach the kitchen, with a status such as preparing or served?
- Should tables show as free or occupied, and can bills be split or tables merged?
