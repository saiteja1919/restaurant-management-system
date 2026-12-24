# Expense reports

Admins log expenses in **Accounting → Invoices and expenses**. Captains log expenses in
**My expenses** for their assigned restaurants and see their own reports there.
Each report records its restaurant, label, amount, spend method, submitter, and submission time.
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
contribute no outflow. Approving Cash immediately marks it **Reimbursed**. Card
and UPI stay **Approved** until an admin records reimbursement after the
submitter is paid. The report records the
admin and timestamp for each decision or reimbursement.
Admins can include an optional reason when rejecting an expense. Captains
can read the reason on their rejected report, choose **Edit and resubmit**, and correct the same record for another review.

Accounting shows one **Cash flow** panel with Cash, Card, and UPI rows,
**Inflow**, **Expenses**, and **Net** columns, and a **Total** footer. Net subtracts reimbursed expense outflow from
customer inflow for each method and overall. The location and date filters apply to the totals and accounting
records. The record type filter shows invoices, expenses, or both.
Reimbursed expenses use their reimbursement date. Reports in review, approved
reports, and rejected reports use their submission date. Date filters use local
midnight and include the full end date.

See the [expense report scenarios](../backend/tests/expense_reports.feature).

## Spend methods and dashboard analytics

### Log the spend method

Every new expense must record exactly one **Spend method**: **Cash**, **Card**, or
**UPI** (`cash`, `card`, or `upi` in the API). Card and UPI are separate choices,
not a combined option. The method describes how the expense was originally paid.
Missing or unsupported methods must produce a field validation error. Split
expense payments are not supported.

Admins and captains select the method when logging an expense. Expense lists,
expanded details, and prefilled correction forms display it. The submitter or an
admin can correct the method while a report is In review or Rejected, under the
existing edit/resubmission permissions. Changes appear in edit history. Approved
and Reimbursed reports remain locked against value changes.

### Approval and reimbursement

| Spend method | Admin approval result | Later action | Accounting outflow date |
| :--- | :--- | :--- | :--- |
| Cash | Records approval and immediately marks the report Reimbursed | None | Approval time, also recorded as reimbursement time |
| Card | Approved | Admin records reimbursement after the submitter is paid | Recorded reimbursement time |
| UPI | Approved | Admin records reimbursement after the submitter is paid | Recorded reimbursement time |

Cash follows In review → Approved → Reimbursed in one atomic approval action;
there is no separate manual reimbursement step or lasting Approved state. Record
the approving admin and timestamp for both approval and automatic reimbursement.
The UI explains this outcome before approval and shows Reimbursed afterward.
Card and UPI stay Approved until an admin explicitly records reimbursement.

Rejecting any method creates no outflow. Captains cannot approve or reimburse
reports. Repeated or concurrent approval/reimbursement requests must never create
a second outflow or replace the original approval/reimbursement attribution.

### Dashboard totals and final net

The Accounting dashboard uses one **Cash flow** panel. Its header highlights the
overall net. On larger screens, a table shows Cash, Card, and UPI rows with
**Inflow**, **Expenses**, and **Net** columns and a separated **Total** footer.
The Net column has a subtle background and stronger text; negative net amounts
are red. On mobile, each method becomes a compact row with its three labeled
amounts underneath. A note explains: “Expenses include reimbursed reports.”
Expense totals include only Reimbursed
reports: Cash enters outflow immediately on approval; Card and UPI enter only
when their later reimbursement is recorded. In review, Approved, and Rejected
reports contribute no outflow. Customer inflow remains unchanged by expenses.

Outflow is attributed to the expense's original spend method. The
method used to reimburse the submitter is a separate, still-deferred field; these
figures therefore describe net by spend method, not reconciled bank balances.

For each method, **net = customer inflow − reimbursed expense outflow**. Each
Total is the sum of its three methods; total net also equals total inflow minus
total outflow. Show zero values and allow negative nets.

Example of the summary:

| Method | Inflow | Expenses | Net |
| :--- | ---: | ---: | ---: |
| Cash | 450.00 | 40.00 | 410.00 |
| Card | 100.00 | 20.00 | 80.00 |
| UPI | 150.00 | 10.00 | 140.00 |
| **Total** | **700.00** | **70.00** | **630.00** |

Apply the same selected location and local date range to the panel, across all
matching records rather than only the visible page. Preserve the current date
rules: invoices use checkout time, reimbursed expenses use reimbursement time,
and other expense statuses use submission time for list filtering. A cash
expense approved on a later day contributes outflow on that approval day.

Record type filters the list only. The existing invoice payment-method filter
continues to filter invoice rows and inflow only; it does not filter expense
outflow. Net uses the inflow and outflow actually displayed. A single-method
invoice filter can therefore leave negative nets under other methods. The
unfiltered summary shows the complete three-method comparison above.

### Migration policy: older expenses default to Cash

Backfill every existing expense with no spend method to **Cash**, regardless of
status. This is an agreed migration assumption, not evidence of the original
payment method. Preserve existing statuses, amounts, submission and decision
attribution, reimbursement timestamps, receipts, and edit history.

Do not automatically reimburse older Approved reports during migration. They
remain Approved and can use the existing manual reimbursement action. Cash
approval automatically reimburses reports approved after rollout. Existing
Reimbursed expenses count under Cash on their original reimbursement dates;
reports in other statuses still contribute no outflow. Re-running the migration
must preserve methods already recorded, including Card and UPI.

### Database changes

The `expense_reports` table includes **`spend_method`**, a non-null string with a
Cash database default and a check constraint allowing only `cash`, `card`, and
`upi`. The default supports backfilling old rows; new create/value-edit API
requests still require an explicit valid method. Apply the same column and
constraint to fresh databases and existing SQLite/PostgreSQL databases. The
migration must be safe to repeat and must never overwrite an existing method.

Reuse `approved_by_user_id`, `approved_at`, `reimbursed_by_user_id`,
`reimbursed_at`, and the existing status values. Cash approvals set both
sets of attribution fields and status Reimbursed in one transaction; Card and
UPI retain the two-step flow. No new status or reimbursement table is needed.

Reuse the JSON `changes` column in `expense_edits` for spend-method before/after
values. The migration does not rewrite old edit entries or create staff edit
entries for the bulk backfill. Receipt and customer payment tables need no
schema changes. Compute per-method outflow and net from existing amounts and
statuses; do not store dashboard totals or net balances in new columns/tables.

`GET /accounting/summary` returns method breakdowns (`cash`, `card`, `upi`,
`total`) in `inflow`, `outflow`, and `net_by_method`. For compatibility, it also
retains `outflow.expenses` as an alias of `outflow.total` and the overall `net`
string. Calculations use exact integer paise across all matching records.

See the [expense acceptance scenarios](../backend/tests/expense_reports.feature).

## Pending

- Support PDF receipt attachments (receipt photos are implemented).
- Record when an expense was incurred and assign it a category.
- Record the reimbursement payment method and reference.


## Corrections, person names, and receipt photos

Every new or edited expense requires a nonblank person name (up to 200 characters), stored separately from the signed-in submitting account for shared devices. Legacy records without a person name remain readable.

An admin or the submitting account can edit an In review expense or edit and resubmit a rejected expense using `PUT /expense-reports/{id}`. This retains the expense ID, replaces its editable fields, clears the rejection, and returns it to In review. Approved and reimbursed expenses cannot be edited. In-review corrections stay In review. Captains cannot resubmit expenses submitted by another account. Admins can correct any In review or rejected expense; the original submitting account remains recorded. The UI labels these actions Edit expense and Edit and resubmit, respectively.

Each expense can have one optional receipt photo. The browser converts JPG, PNG, or WebP images (up to 10 MB input) to JPEG, strips metadata through canvas rendering, and limits uploads to 250,000 bytes. The backend uploads photos using Cloudinary's authenticated image delivery type. `expense_receipts` stores the expense ID, Cloudinary asset ID/public ID, canonical authenticated URL, format, size, and upload timestamp. New photos are not stored as database image bytes.

Cloudinary upload failures do not block saving otherwise valid expense details. Create/edit responses succeed with a separate `receipt_error` message when uploading a supplied photo fails; the photo is not attached, and any existing receipt is preserved. The UI confirms the expense was saved and shows the error only in the receipt section. The selected photo stays in the open form for a manual retry; closing the form still keeps the saved expense. New uploads have no temporary database storage or automatic upload retries. Submitting without a photo does not require Cloudinary to be available. Upload errors do not change the report to the review status Rejected.

The submitter or an admin can attach or replace a receipt later using `PUT /expense-reports/{id}/receipt` with `receipt_photo`. This receipt-only action works in every review status and preserves the expense ID, values, submitter, submission time, review decisions, and reimbursement details. Successful uploads add an audit entry; a failed retry returns an upload error without changing the expense, existing receipt, or history. Expand the saved expense and choose **Attach receipt photo** or **Replace receipt photo** to select a photo and retry. After closing the original form, staff must select the photo again because failed uploads are not retained.

Receipt storage reuses the existing `CLOUDINARY_CLOUD_NAME`, `CLOUDINARY_API_KEY`, and `CLOUDINARY_API_SECRET` backend environment variables. On restart, the backend creates missing receipt tables and adds the nullable person-name and receipt-action columns to existing tables. Schema upgrades are safe to repeat and preserve previous edit history, whose receipt action remains empty.

Only the submitting account and admins can request `GET /expense-reports/{id}/receipt`. After authorization, the response includes `url` and `expires_in: 300`: a time-limited Cloudinary download link generated on demand. Responses use `Cache-Control: no-store`. Cloudinary's canonical URL is a storage reference, not an unrestricted public viewing link. Shared download links can be used by their holder until expiry.

Photos remain until manually removed. `DELETE /expense-reports/{id}/receipt` removes the attachment reference and records the editing account in history. Removing or replacing an asset adds its public ID to `expense_receipt_deletions` in the same database transaction. Cleanup calls Cloudinary with authenticated delivery type and CDN invalidation; failures retain the queue entry for retry. Run `python manage_receipts.py cleanup` periodically (for example from a scheduler) and to drain any backlog. Create/edit/delete requests also attempt a small batch of pending deletions. Cloudinary cache invalidation is asynchronous; backup retention is managed separately in the Cloudinary account.

Legacy binary photos remain readable during rollout. `python manage_receipts.py migrate` uploads them to authenticated Cloudinary storage, saves the references, and clears image bytes only after each successful upload and database commit. The command is restartable. Its storage-only migration preserves the original upload time and does not create a user edit event. The nullable `image` column remains only for compatibility with unmigrated rows. Database failures queue newly uploaded orphan assets for cleanup.

## Edit history and shared accounts

Expand a report to see **Edit history**. Every changed expense value and receipt addition, replacement, or removal records the authenticated user ID, account name at edit time, and UTC timestamp. Before/after values retain correction details and previous rejection reasons without retaining deleted image bytes. Original submitter and submission time remain unchanged. Existing edits made before this feature do not have retroactive history.

Captains can list, open, and edit only expenses submitted through their account, including all people who share that login. Admins can access all expenses. A typed person name identifies who incurred the expense; audit history identifies the logged-in account and cannot independently prove the physical person using a shared login.

## Limitation: restaurant names in edit history

Expense edit history stores restaurant IDs and resolves display names from the available restaurant catalog. It does not duplicate restaurant names in each history entry. Renaming a restaurant therefore changes the name displayed in older expense history: the name at the time of the edit is not preserved. This is an accepted trade-off; restaurant rename history is not maintained. If an ID cannot be resolved from the available catalog, the UI shows **Unavailable restaurant**.
