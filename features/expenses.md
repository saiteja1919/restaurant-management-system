# Expense reports

Admins log expenses in **Accounting → Invoices and expenses**. Captains log expenses in
**My expenses** for their assigned restaurants and see their own reports there.
Each report records its restaurant, label, amount, submitter, and submission time.
Staff can add an optional description when they log an expense.
The **Expense reports** and **My expenses** views show 20 matching reports per page,
newest first. Their filters cover restaurant, status, report date, amount range,
label or description text, and (for admins) submitter. Changing a filter returns
to the first page.

The Accounting landing view lists only **Reimbursed expenses**, since these are
the expense reports counted as outflow in the net calculation. The separate
**Expense reports** page contains all statuses and the detailed filters.

Reports start **In review**. An admin can open a report from **Expense reports** and
approve or reject it. Rejected reports stay visible with the decision and
contribute no outflow. After the submitter has been paid for an approved
expense, an admin marks the report **Reimbursed**. The report records the
admin and timestamp for each decision or reimbursement.
Admins can include an optional reason when rejecting an expense. Captains
can read the reason on their rejected report and log a new expense from it.

Accounting shows Cash, Card, UPI, and Total under **Inflow**. **Outflow** shows
one Expenses total from reimbursed reports. **Net** subtracts that total from
customer inflow. The location and date filters apply to the totals and accounting
records. The record type filter shows invoices, expenses, or both.
Reimbursed expenses use their reimbursement date. Reports in review, approved
reports, and rejected reports use their submission date. Date filters use local
midnight and include the full end date.

See the [expense report scenarios](../backend/tests/expense_reports.feature).

## Pending

- Attach a receipt photo or PDF to an expense report.
- Record when an expense was incurred and assign it a category.
- Copy a rejected report into a new submission for correction, with the original decision kept in history.
- Record the reimbursement payment method and reference.
