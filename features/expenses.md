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
can read the reason and choose **Edit and resubmit** to correct the same rejected report.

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
- Record the reimbursement payment method and reference.


## Edit and resubmit

Admins can edit any In review or rejected expense. Captains can view and edit only expenses submitted through their account. Choose **Edit expense** for In review reports, or **Edit and resubmit** for rejected ones. Approved and reimbursed reports cannot be edited.

Corrections keep the expense ID, original submitter, and submission timestamp. Rejected reports return to In review. Edit history records the editing account, time, and before/after values, including the previous rejection reason. Shared accounts identify the login used, not the physical person using it.

## Limitation: restaurant names in edit history

Expense edit history stores restaurant IDs and resolves display names from the available restaurant catalog. It does not duplicate restaurant names in each history entry. Renaming a restaurant therefore changes the name displayed in older expense history: the name at the time of the edit is not preserved. This is an accepted trade-off; restaurant rename history is not maintained. If an ID cannot be resolved from the available catalog, the UI shows **Unavailable restaurant**.
