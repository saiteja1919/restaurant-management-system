# product.md

A restaurant management system for owners and restaurant staff, covering order taking, billing, expenses and monthly meal subscriptions.

## Implementation progress

Takeaway and dine-in ordering, checkout, and payment recording are available in both the backend and frontend. See the [orders](features/orders.md) and [checkout and payment](features/checkout-and-payment.md) specs for the current workflows.

| Feature | Status |
| :--- | :--- |
| [Restaurant setup](features/restaurants.md) | Backend and frontend implemented |
| [Menu setup and restaurant assignment](features/menus.md) | Backend and frontend implemented |
| [Menu items and portion prices](features/menus.md) | Backend and frontend support item creation, editing, discontinuation, and restoration. Each restaurant can change an item on a shared menu for itself (name, category, description, image, prices) and mark it available, out of stock, or discontinued there. |
| [Menu item CSV import and export](frontend/README.md#bulk-menu-items-csv) | Frontend supports CSV import and export. The backend saves imported items in a single batch. |
| [Takeaway orders](features/orders.md#takeaway-screen) | Staff can start and edit orders with optional customer details, look up invoices, and reopen in-progress or awaiting-payment orders from the location's pending list. |
| [Dine-in orders](features/orders.md#dine-in-tables) | Staff can take orders by table, see running subtotals on occupied tables, and transfer in-progress orders within the same location. Unpaid bills keep their tables occupied. |
| [Order editing](features/orders.md#order-summary) | Staff can save items in batches and manage individual saved entries from grouped summary rows. Abandonment records the reason, staff member, and time. |
| [Order history](features/orders.md#orders-view) | Backend and frontend list accessible orders across locations, with type and status filters and links to saved orders. Dine-in and takeaway orders share a per-location invoice sequence. |
| [Checkout](features/checkout-and-payment.md#bill-finalization-for-takeaway-and-dine-in) | Checkout locks the bill and records the time and staff member. Admins can see who checked out the order. Zero-balance bills settle automatically. |
| [Payment recording](features/checkout-and-payment.md#payment-recording-for-takeaway-and-dine-in) | Staff can record the full balance against one, two, or three of card, UPI, and cash. Successful payment returns staff to billing for the next bill; paid receipts remain available from Orders for reprinting. |
| [Accounting](features/checkout-and-payment.md#accounting) | Admins see invoices and expense reports, filter the list by location, date, record type, and invoice payment method, and view inflow, outflow, and net for the selected location and dates. Captains can correct a saved UPI reference or submit a missing one from the receipt. |
| [Sales analytics](features/sales-analytics.md) | Admin reporting for finalized sales, collections, trends, peak hours, menu performance, table usage, and repeat customers. |
| [Promo codes](features/promo-codes.md) | Admins create global or restaurant-specific codes from the dashboard or scoped codes from a restaurant detail page. Flat discounts have an optional minimum bill, and percentage discounts have a minimum and cap. Staff can select one code from a dropdown with descriptions and conditions. The bill flags a selected code as inactive when the subtotal falls below its minimum. |
| [Meal subscriptions](features/subscriptions.md) | Planned. Monthly billing and payment. |
| [Expenses](features/expenses.md) | Admins and captains submit expenses under their signed-in account with an optional private receipt photo. Admins and submitters can edit in-review expenses and resubmit rejected ones on the same record. A mandatory person name supports shared accounts; edit history identifies the editing account. Admins approve reports and record reimbursements. Photos remain until manually removed. Expense details are saved even if a receipt upload fails; the error appears only in the photo section, and staff can attach or replace the receipt later. |
| [Branch attendance](features/attendance.md) | Admins manage branch rosters, assigned working hours, and effective-dated changes. Daily logs and reports support one restaurant or all accessible restaurants, with staff branch labels and captain allocation limits. Date, week, and month reports show days, hours, and OT for all staff or one person. Filtered PDF downloads include branch labels and daily breakdowns. |

Active orders and unpaid bills block changes to the menu items they reference. [Menu item changes](features/orders.md#menu-item-changes)

**Expense spend methods:** require Cash,
Card, or UPI as the spend method. Cash approval immediately marks the expense
Reimbursed; Card and UPI are reimbursed later. Accounting shows expenses by
method alongside inflow, ending with net for each method and overall net.
Older expenses without a method default to Cash during migration, preserving
their existing statuses and reimbursement dates. See the
[expense specification](features/expenses.md#spend-methods-and-dashboard-analytics)
and its [acceptance scenarios](backend/tests/expense_reports.feature).

Restaurants keep a menu assigned while an active order or unpaid bill at that location uses one of its items. [Menu assignments](features/menus.md#requirements)

## Pending migration from `feature/login-roles-billing`

These capabilities are implemented on the source branch and await integration with the current orders API and frontend.

- **Accounting sort** pending the decision on checkout time versus a separate payment timestamp.
- **Billing audit and receipt details** including reusable customer records, item name snapshots, who opened each order, and who recorded each payment.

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

Feature specs are in the `features/` directory. They cover [restaurants](features/restaurants.md), [menus](features/menus.md), [users and access](features/users.md), orders, checkout and payment, promo codes, subscriptions, expenses, and [branch attendance](features/attendance.md).
