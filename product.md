# product.md

A restaurant management system for owners and restaurant staff, covering order taking, billing, expenses and monthly meal subscriptions.

## Implementation progress

**Next backend milestone** — Support placing and editing takeaway orders using the restaurant's assigned menus. Each order requires a customer name and gets a pickup number. Phone, email, and comments on item changes are optional. Ask owners how menu price changes should affect orders in progress before adding support for repricing. [Orders spec](features/orders.md)

**Next frontend task** — Connect menu item creation and editing to the existing API. When a user edits one portion price, send the full `prices` map with the other portions preserved. [Menus spec](features/menus.md#fastapi-endpoints)

| Feature | Status |
| :--- | :--- |
| [Restaurant setup](features/restaurants.md) | Backend and frontend implemented |
| [Menu setup and restaurant assignment](features/menus.md) | Backend and frontend implemented |
| [Menu items and portion prices](features/menus.md) | Backend implemented. Frontend integration pending. |
| [Takeaway orders](features/orders.md) | Next backend milestone. Dine-in can follow later. |
| [Checkout and payment](features/checkout-and-payment.md) | Planned after orders. Log split payments across card, UPI, and cash. |
| [Promo codes](features/promo-codes.md) | Planned for checkout |
| [Meal subscriptions](features/subscriptions.md) | Planned. Monthly billing and payment. |
| [Expenses](features/expenses.md) | Planned. Can be developed independently of checkout. |

## Users

- **Owner / main admin:** owns one or more restaurants at different locations and manages their menus.
- **Restaurant staff:** take guest orders, handle billing and checkout, and record expenses.

## Order types

- Dine-in, taken against a table.
- Takeaway, not tied to a table.
- Subscription, a separate category billed monthly and never split into daily orders.

## Scope

- Payments are logged only; there is no payment gateway integration.
- Taxes and service charge are yet to be confirmed.
- Bill cancellation and refunds are out of scope for now.

## Feature files

Feature specs are in the `features/` directory. They cover [restaurants](features/restaurants.md), [menus](features/menus.md), orders, checkout and payment, promo codes, subscriptions, and expenses.
