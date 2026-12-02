# product.md

A restaurant management system for owners and in-restaurant managers, covering order taking, billing, expenses and monthly meal subscriptions.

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
