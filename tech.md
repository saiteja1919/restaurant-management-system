# tech.md

Technical decisions for the restaurant management system.

## Decided

- **Backend:** Python with **FastAPI** (100% API-first REST/JSON + OpenAPI, decoupled from UI so Web now and iOS/Android later share the same backend).
- **Database & Abstraction:**
  - **SQLAlchemy** ORM (SQLite for local dev, PostgreSQL-compatible for production).
  - Strict **feature-scoped Repository interface** between the management/API layer and the DB—no raw SQL or DB session details are exposed outside the repository layer.
  - Each feature owns its tables/models and exposed repository methods.
- **Authentication:** JWT bearer tokens checked by a top-level middleware, with `admin` and `captain` roles (see [features/users.md](features/users.md)).
- **Hosting:** Deferred / out of scope during initial development.

## Open decisions

- Data model per feature (to be defined feature by feature, starting with restaurants and menus)
- Promo code validation rules against the internal database
- Split payments (single UPI or cash payments are logged in `accounting`)

## Constraints so far

- Menu assignments can vary by location. Restaurants can share menus, and menu items carry a category and a price for each portion.
- Item edits after an order is placed must record a reason.
- Expenses are stored as label and amount pairs linked to the entering user.
