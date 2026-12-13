# product.md

A restaurant management system for owners and restaurant staff, covering order taking, billing, expenses and monthly meal subscriptions.

## Implementation progress

Takeaway and dine-in ordering, checkout, and payment recording are available in both the backend and frontend. See the [orders](features/orders.md) and [checkout and payment](features/checkout-and-payment.md) specs for the current workflows.

| Feature | Status |
| :--- | :--- |
| [Restaurant setup](features/restaurants.md) | Backend and frontend implemented |
| [Menu setup and restaurant assignment](features/menus.md) | Backend and frontend implemented |
| [Menu items and portion prices](features/menus.md) | Backend and frontend support item creation, editing, discontinuation, and restoration. |
| [Menu item CSV import and export](frontend/README.md#bulk-menu-items-csv) | Frontend supports CSV import and export. The backend saves imported items in a single batch. |
| [Takeaway orders](features/orders.md) | Backend and frontend support order entry, optional customer details, invoice lookup, item and customer detail edits, abandonment with a reason, checkout, and payment. |
| [Dine-in orders](features/orders.md) | Backend and frontend support order entry by table, occupied table lookup, transfers, batch item additions, checkout, and payment recording. |
| [Order history](features/orders.md#orders-view) | Backend and frontend list accessible orders across locations, with type and status filters and links to saved orders. Dine-in and takeaway orders share a per-location invoice sequence. |
| [Checkout](features/checkout-and-payment.md) | Backend and frontend finalize takeaway and dine-in bills, record checkout attribution, and settle zero balances automatically. |
| [Payment recording](features/checkout-and-payment.md) | Backend and frontend record single-method or split card, UPI, and cash payments for finalized bills. |
| [Promo codes](features/promo-codes.md) | Admins can create global or restaurant-specific flat and capped percentage discounts. Staff can apply one eligible code per in-progress order. Checkout locks the code and discount. |
| [Meal subscriptions](features/subscriptions.md) | Planned. Monthly billing and payment. |
| [Expenses](features/expenses.md) | Planned. Can be developed independently of checkout. |

Active orders and unpaid bills block changes to the menu items they reference. [Menu item changes](features/orders.md#menu-item-changes)

Restaurants keep a menu assigned while an active order or unpaid bill at that location uses one of its items. [Menu assignments](features/menus.md#requirements)

## Pending migration from `feature/login-roles-billing`

These capabilities are implemented on the source branch and await integration with the current orders API and frontend.

- **Admin accounting dashboard and reporting API** with payment history, filters for restaurant, payment method, and date, and totals.
- **Billing audit and receipt details** including reusable customer records, item name snapshots, who opened each order, quantity changes with staff and timestamps, who recorded each payment and when, and optional UPI references.
- **Occupied-table count guard** to prevent reducing the table count below an occupied table number. The current grid keeps affected occupied tables visible until their orders close.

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
