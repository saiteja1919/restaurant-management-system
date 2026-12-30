# Backend

FastAPI + SQLAlchemy API for the restaurant management system. Product and feature specs live at the repo root ([product.md](../product.md), [tech.md](../tech.md), [features/](../features)).

## Run

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install --upgrade pip && pip install --group test   # or: uv sync --group test
python create_admin.py        # first time only: create your admin login
uvicorn main:app --reload   # http://127.0.0.1:8000/docs
pytest
```

## Deploy on Render

Create a PostgreSQL instance and a Python Web Service in the same region. Set the service root to `backend`.

| Setting | Value |
| --- | --- |
| Build command | `python -m pip install --upgrade pip && python -m pip install --group app` |
| Start command | `uvicorn main:app --host 0.0.0.0 --port $PORT` |
| `DATABASE_URL` | The PostgreSQL internal connection URL |
| `FRONTEND_ORIGIN` | The public HTTPS origin of the frontend, such as `https://your-frontend.onrender.com` |
| `JWT_SECRET` | A random secret of at least 32 characters |

The API creates the current schema on an empty database at startup. To create the first admin from your machine, set `DATABASE_URL` to the external PostgreSQL URL in that terminal and run `python create_admin.py` from `backend`. Local runs default to SQLite when `DATABASE_URL` is unset.

Create a Render Static Site with root `frontend`, build command `npm ci && npm run build`, and publish directory `dist`. Set `VITE_API_URL` to the backend's public HTTPS origin and add a rewrite from `/*` to `/index.html`.

## Menu image uploads (Cloudinary)

Create a Cloudinary account and copy the cloud name, API key, and API secret from its product environment credentials. Set `CLOUDINARY_CLOUD_NAME`, `CLOUDINARY_API_KEY`, and `CLOUDINARY_API_SECRET` in `backend/.env` or the backend process environment and restart the backend. See `.env.example`; existing process environment values take precedence. Keep the API secret out of the frontend and source control. No unsigned upload preset is needed.

Admins can upload JPG, PNG, and WebP photos in Add/Edit item. The browser uploads directly using server-signed fixed parameters; the database stores the returned HTTPS URL. Uploads are resized to at most 1600 × 1600 pixels. The UI accepts up to 5 MB per image; configure a signed Cloudinary upload preset/account policy if a provider-enforced size cap is needed.

For CSV imports, upload photos in the import dialog first, then put their exact filenames in `image_url` (for example `paneer.jpg`). Choose the CSV afterward and review before saving. Existing hosted URLs continue to work and are not copied to Cloudinary. Filenames must be unique within an import. A missing filename blocks preview. Successfully uploaded images remain in Cloudinary if the form is cancelled or the image is replaced; cleanup is manual in the Cloudinary media library. This release stores URLs and does not automatically delete shared assets.


## Optional bill charges

Optional bill charges are added automatically at startup to existing orders and finalized bills, with zero defaults that preserve historical totals. Restart the backend after updating to apply this repeatable SQLite/PostgreSQL schema upgrade. See [billing charges](../features/checkout-and-payment.md#optional-delivery-and-packaging-charges).

## Attendance working hours and reports

Restart the backend after updating. Startup adds `attendance_roster.normal_work_minutes` with an 11-hour (`660` minute) default and creates `attendance_work_schedules` for future effective-dated assignments. The upgrade is repeatable on SQLite and PostgreSQL and preserves existing punches and corrections. Existing roster members receive the 11-hour default; later changes take effect after today and do not alter older attendance calculations.

Use **Staff → Attendance roster** to set hours for new staff or schedule a change, then **Attendance → Report** for all-staff or person-specific date, week, and month reports. Reports total completed visits and show days worked, worked hours, OT, and incomplete days. See [attendance rules and API](../features/attendance.md).

Choose **All restaurants** in the daily log, report, or admin roster to view staff together with branch labels. Combined reads use `/attendance` and `/attendance/report`; combined PDF exports use `/attendance/report.pdf`. The server limits captains to their current restaurant allocations, including historical access, and new punches still target the member's own active branch. Single-restaurant endpoints remain available.

Choose **Download PDF** in the report to save the current filters, totals, and complete daily breakdown. The authenticated backend endpoint generates paginated PDFs with ReportLab. After updating an existing installation, run `python -m pip install --group app` from `backend` and restart the API to install the new PDF dependency. Test installations use `--group test`, which also installs the PDF reader used by export checks.

## Expense update and receipt storage

Restart the backend after updating: startup adds `expense_reports.spend_method`
with a non-null Cash default and a check constraint for `cash`, `card`, and `upi`.
All older expenses default to Cash without changing status, amounts, timestamps,
or history. Existing Approved reports retain manual reimbursement. New expense
create/value-edit requests must explicitly supply `spend_method`; Cash approval
also records reimbursement in the same transaction. Card and UPI reimbursements
are recorded later. Accounting exposes per-method expense and net totals. These
schema upgrades are safe to repeat.

Startup also creates missing `expense_receipts`, `expense_edits`, and `expense_receipt_deletions` tables and adds nullable `incurred_by` and `expense_edits.receipt_action` columns to existing tables. These schema upgrades are safe to repeat and preserve existing expense history; older edit entries have no receipt action. Receipts are uploaded to authenticated Cloudinary storage using the existing `CLOUDINARY_CLOUD_NAME`, `CLOUDINARY_API_KEY`, and `CLOUDINARY_API_SECRET` variables. No new environment variables are required. The database keeps asset references and audit history. Receipt viewing generates five-minute links after authorization. Photos are kept until manually removed. See [expense reports](../features/expenses.md) for size limits, permissions, correction APIs, and retention details.


Receipt photos are optional. Cloudinary upload failures do not prevent valid expense details from being saved: create/edit responses include a separate `receipt_error`, while any existing receipt is preserved. The UI displays this error only beside the photo input. Staff can retry using `PUT /expense-reports/{id}/receipt` without resubmitting the expense or changing its review status. A failed receipt-only retry returns an upload error and leaves the report unchanged. New uploads are not saved temporarily in the database or retried automatically. Submitting without a photo does not depend on Cloudinary availability.

From `backend`, run `python manage_receipts.py migrate` once to move any legacy database photos to Cloudinary. Run `python manage_receipts.py cleanup` periodically to retry queued deletions. Both commands use the configured `DATABASE_URL` and backend `.env`; back up the intended database before migration. Failed uploads keep legacy bytes intact. Cleanup requests CDN invalidation, and provider failures leave durable queue entries. Cloudinary backup retention is separate from this application's manual photo removal.
