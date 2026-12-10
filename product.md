# product.md

A restaurant management system for owners and restaurant staff, covering order taking, billing, expenses and monthly meal subscriptions.

## Implementation progress

The next frontend task is to **connect takeaway order entry to the existing API**. [Orders spec](features/orders.md#fastapi-endpoints)

| Feature | Status |
| :--- | :--- |
| [Restaurant setup](features/restaurants.md) | Backend and frontend implemented |
| [Menu setup and restaurant assignment](features/menus.md) | Backend and frontend implemented |
| [Menu items and portion prices](features/menus.md) | Backend and frontend implemented for item creation and editing. |
| [Menu item CSV import and export](frontend/README.md#bulk-menu-items-csv) | Frontend supports CSV import and export. The backend saves imported items in a single batch. |
| [Takeaway orders](features/orders.md) | Backend implemented for placement with optional customer details, lookup by order ID or by pickup number at a location, item and customer detail edits, and abandonment with a reason. Frontend integration is pending. |
| [Dine-in orders](features/orders.md) | Backend implemented for order entry by table, active-order lookup, and transfers to available tables. Frontend integration is pending. |
| [Checkout](features/checkout-and-payment.md) | Backend finalizes takeaway and dine-in bills and settles zero balances automatically. |
| [Payment recording](features/checkout-and-payment.md) | Backend records one card, UPI, or cash payment per finalized bill. Split payments are deferred. |
| [Promo codes](features/promo-codes.md) | Backend supports one flat discount code per in-progress order. Checkout locks the code and discount. |
| [Meal subscriptions](features/subscriptions.md) | Planned. Monthly billing and payment. |
| [Expenses](features/expenses.md) | Planned. Can be developed independently of checkout. |

The backend temporarily blocks menu price changes for portions used by orders in progress while owners decide the repricing policy. [Temporary price-change rule](features/orders.md#temporary-rule-for-menu-price-changes)

## Users

- **Owner / main admin:** owns one or more restaurants at different locations and manages their menus.
- **Captain:** works at the restaurants allocated to them.

Managers use the same admin role as the owner. See [users and access](features/users.md).

## Order types

- Dine-in, taken against a table.
- Takeaway, not tied to a table.
- Subscription, a separate category billed monthly and never split into daily orders.

## Scope

- Payments are logged only; there is no payment gateway integration.
- Taxes and service charge are yet to be confirmed.
- Bill cancellation and refunds are out of scope for now.

## Feature files

Feature specs are in the `features/` directory. They cover [restaurants](features/restaurants.md), [menus](features/menus.md), [users and access](features/users.md), orders, checkout and payment, promo codes, subscriptions, and expenses.
