# tech.md

Technical decisions for the restaurant management system.

## Decided

- **Backend:** Python with **FastAPI** (100% API-first REST/JSON + OpenAPI, decoupled from UI so Web now and iOS/Android later share the same backend).
- **Database & Abstraction:**
  - **SQLAlchemy** ORM (SQLite for local dev, PostgreSQL-compatible for production).
  - Strict **feature-scoped Repository interface** between the management/API layer and the DB—no raw SQL or DB session details are exposed outside the repository layer.
  - Each feature owns its tables/models and exposed repository methods.
- **Hosting:** Deferred / out of scope during initial development.
- **Authentication:** JWT bearer tokens checked by a top-level middleware, with `admin` and `captain` roles (see [features/users.md](features/users.md)).

## Open decisions

- Data model per feature (to be defined feature by feature, starting with restaurants and menus)
- Promo code validation rules against the internal database

## Expense spend methods and reporting

- Require a spend method (`cash`, `card`, or `upi`) on expense create and value-edit requests, return it in reads, and include corrections in edit history. Receipt-only operations preserve it.
- Approving a Cash report must atomically save approval and reimbursement attribution and finish as Reimbursed. Card and UPI approval finishes as Approved; a later admin action records reimbursement. Repeated or concurrent actions must not double-count outflow or overwrite the first attribution.
- Reporting must aggregate reimbursed expense amounts by their original spend method and reimbursement timestamp. Cash uses its automatic reimbursement time at approval. Return Cash, Card, UPI, and Total for expense outflow and net alongside the existing inflow breakdown. Compute money with the existing exact monetary representation and aggregate across the full filtered dataset before pagination.
- Frontend forms and report details expose the spend method. Accounting uses one Cash flow panel: method rows, Inflow/Expenses/Net columns, a Total footer, and overall net in the header. Mobile rows show labeled amounts. Preserve current location/date and invoice-only payment-method filter behavior.
- Add `expense_reports.spend_method` as a non-null string with database default `cash` and a check constraint for `cash`, `card`, and `upi`. Backfill every older expense without a method to Cash, preserving existing methods on repeated migration runs. New create/value-edit API requests still require an explicit method. Apply equivalent constraints to fresh and existing SQLite/PostgreSQL databases.
- Preserve existing statuses, timestamps, audit history, receipts, and amounts during migration. Older Approved reports remain Approved and retain manual reimbursement; automatic Cash reimbursement applies to approvals after rollout. Existing Reimbursed reports enter the Cash breakdown on their original reimbursement dates.
- Reuse existing approval/reimbursement columns, status values, and the JSON `expense_edits.changes` field. No new tables, stored dashboard balances, receipt schema changes, or customer-payment schema changes are required. See [database changes](features/expenses.md#database-changes).

Startup migration adds the spend-method column automatically; it is safe to repeat.
The summary API retains the overall `net` string and `outflow.expenses` alias,
and adds `outflow` method/total keys and `net_by_method` method/total keys.
See the [expense specification](features/expenses.md#spend-methods-and-dashboard-analytics)
and [acceptance scenarios](backend/tests/expense_reports.feature).

## Branch attendance

- Combined daily-log, JSON-report, and PDF endpoints scope restaurant IDs on the server using the current user's allocations. Admins can include all branches and archived history. Combined responses use a null restaurant ID and include accessible restaurant metadata. Daily entries retain their own recording eligibility, and punches always use the member's real branch ID.

- Generate authenticated attendance PDF downloads on the backend with ReportLab, reusing the JSON report calculation and branch access rules. Return an attachment with no-store caching; render repeating table headers, page numbers, wrapped text, and the complete filtered daily breakdown. Fetch the PDF as a Blob with the existing bearer header, using the loaded report date to preserve filter consistency.

- Store each member's initial normal work duration in minutes (default 660), with later assignments in an effective-dated schedule table. Future changes do not rewrite the baseline or earlier assignments. Startup backfills the new baseline column on SQLite and PostgreSQL without rewriting punches.
- Reports sum completed daily intervals in integer seconds, exclude breaks and unmatched check-ins, and apply OT per attendance date against that date's assignment. Only extra time above one hour qualifies; once qualified, all extra time counts. Period filters resolve to a local date, Monday–Sunday week, or calendar month and retain existing branch access rules.

- Reuse existing restaurant IDs and enforce restaurant allocations on the server when captains read logs or record punches. Roster management and corrections to saved punches require admin access.
- Keep employee identity separate from login identity. Use the selected date to keep former staff visible in historical logs for the time they were on the roster.
- Store timestamps in UTC, with separate attendance and entry times, and keep the original recording account when an admin corrects a punch. The `ATTENDANCE_TIME_ZONE` backend setting defines the local attendance date for the deployment and defaults to `Asia/Kolkata`.
- Lock writes to serialize punch creation and correction for an employee. Validate the resulting sequence before applying a change, and enforce unique punch times per employee and date. See the [attendance specification](features/attendance.md) and [acceptance scenarios](features/branch-attendance.feature).

## Constraints so far

- Menu assignments can vary by location. Restaurants can share menus, and menu items carry a category and a price for each portion.
- Takeaway item edits can include an optional comment after the order is placed.
- Expense reports store label, amount, and submission/review details. In-review and rejected reports can be corrected in place by their submitter or an admin. Every create/edit requires a separate person name for shared accounts. An append-only edit history attributes changed fields and receipt actions to an account and timestamp. Optional receipt photos are compressed to at most 250,000 bytes and stored as authenticated Cloudinary assets. The `expense_receipts` table holds asset references, with authorized five-minute viewing URLs and durable deletion retries in `expense_receipt_deletions`. Create/edit requests save valid expense details even when the Cloudinary upload fails, returning a separate `receipt_error` without changing the existing receipt. A receipt-only `PUT /expense-reports/{id}/receipt` allows authorized manual retries in any review status without resubmitting or changing expense details. New photos have no temporary database storage or automatic upload retries. Expenses without a photo can be submitted while Cloudinary is unavailable.

## Accepted limitation: restaurant name history

Restaurant references in expense edit history store IDs, not name snapshots. The UI displays the latest name when it can resolve the ID from the available catalog. Older history entries consequently reflect later renames. Historical restaurant names and rename history are not preserved; this trade-off avoids duplicating names across expense history records.
