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
can read the reason on their rejected report, choose **Edit and resubmit**, and correct the same record for another review.

Accounting shows Cash, Card, UPI, and Total under **Inflow**. **Outflow** shows
one Expenses total from reimbursed reports. **Net** subtracts that total from
customer inflow. The location and date filters apply to the totals and accounting
records. The record type filter shows invoices, expenses, or both.
Reimbursed expenses use their reimbursement date. Reports in review, approved
reports, and rejected reports use their submission date. Date filters use local
midnight and include the full end date.

See the [expense report scenarios](../backend/tests/expense_reports.feature).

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
