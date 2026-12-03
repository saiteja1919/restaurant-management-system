# product.md

A restaurant management system for owners and in-restaurant managers, covering order taking, billing, expenses and monthly meal subscriptions.

## Implementation progress

**Next backend milestone** — Let a manager place a dine-in order against a restaurant table or place a takeaway order. Use the restaurant's assigned menus, save the selected portion and unit price on each order line, and record a reason when an item is added or removed after placement. [Orders spec](features/orders.md)

**Next frontend task** — Connect menu item creation and editing to the existing API. When a user edits one portion price, send the full `prices` map with the other portions preserved. [Menus spec](features/menus.md#fastapi-endpoints)

| Feature | Status |
| :--- | :--- |
| [Restaurant setup](features/restaurants.md) | Backend and frontend implemented |
| [Menu setup and restaurant assignment](features/menus.md) | Backend and frontend implemented |
| [Menu items and portion prices](features/menus.md) | Backend implemented. Frontend integration pending. |
| [Dine-in and takeaway orders](features/orders.md) | Next backend milestone |
| [Checkout and payment](features/checkout-and-payment.md) | Planned after orders. Log split payments across card, UPI, and cash. |
| [Promo codes](features/promo-codes.md) | Planned for checkout |
| [Meal subscriptions](features/subscriptions.md) | Planned. Monthly billing and payment. |
| [Expenses](features/expenses.md) | Planned. Can be developed independently of checkout. |

## Users

- **Owner / main admin:** owns one or more restaurants at different locations and manages their menus.
- **In-restaurant manager:** takes guest orders, handles billing and checkout, and records expenses.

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
