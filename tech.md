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

## Constraints so far

- Menu assignments can vary by location. Restaurants can share menus, and menu items carry a category and a price for each portion.
- Takeaway item edits can include an optional comment after the order is placed.
- Expense reports store label, amount, and submission/review details. In-review and rejected reports can be corrected in place by their submitter or an admin. Every create/edit requires a separate person name for shared accounts. An append-only edit history attributes changed fields and receipt actions to an account and timestamp. Optional receipt photos are compressed to at most 250,000 bytes and stored as authenticated Cloudinary assets. The `expense_receipts` table holds asset references, with authorized five-minute viewing URLs and durable deletion retries in `expense_receipt_deletions`. Create/edit requests save valid expense details even when the Cloudinary upload fails, returning a separate `receipt_error` without changing the existing receipt. A receipt-only `PUT /expense-reports/{id}/receipt` allows authorized manual retries in any review status without resubmitting or changing expense details. New photos have no temporary database storage or automatic upload retries. Expenses without a photo can be submitted while Cloudinary is unavailable.

## Accepted limitation: restaurant name history

Restaurant references in expense edit history store IDs, not name snapshots. The UI displays the latest name when it can resolve the ID from the available catalog. Older history entries consequently reflect later renames. Historical restaurant names and rename history are not preserved; this trade-off avoids duplicating names across expense history records.
