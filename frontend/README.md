# Frontend — Tablewise

React + Vite web client for the restaurant management system, built with [Untitled UI React](https://www.untitledui.com/react) components (React Aria + Tailwind CSS v4).

## Run locally

Start the backend first (see [`../backend`](../backend/README.md)) so it listens on `http://127.0.0.1:8000`, then:

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173
```

The Vite dev server proxies `/api/*` to the backend, so no CORS setup is needed. To point at a different backend, set `API_PROXY_TARGET=http://host:port` (dev) or `VITE_API_URL=https://api.example.com` (build).

```bash
npm run build      # type-check + production build into dist/
```

## Screens

| Route | What it does | API used |
|---|---|---|
| `/` | Dashboard: totals, recent restaurants, setup checklist | `GET /restaurants`, `GET /restaurants/{id}/menus` |
| `/restaurants` | Searchable restaurant table, add-restaurant modal | `GET /restaurants`, `POST /restaurants` |
| `/restaurants/:id` | Restaurant profile, assigned menus, assign / create-and-assign menu | `GET /restaurants/{id}`, `GET /restaurants/{id}/menus`, `POST /menus`, `POST /restaurants/{id}/menus/{menu_id}` |
| `/menus` | Menu catalog with item count, brand and where each menu is served | `GET /restaurants/{id}/menus`, `GET /menus/{id}`, `POST /menus` |
| `/menus/:id` | Menu items grouped by category; add / edit items with portion prices; CSV import & export | `GET /menus/{id}`, `POST /menus/{id}/items`, `PATCH /menu-items/{id}`, `POST /menus/{id}/items/batch` |
| `/staff` | Users, roles and restaurant allocation (admin) | `GET /users`, `POST /users`, `PATCH /users/{id}` |

Signed-out visitors see the sign-in page. Captains only get their allocated restaurants; everything else is for admins.

Validation errors from FastAPI (422) are shown next to the matching form field.

## Bulk menu items (CSV)

On a menu's page, **Import CSV** adds or updates many items at once. Download the starter file from the import dialog, or use [`public/menu-items-template.csv`](public/menu-items-template.csv) (also served at `/menu-items-template.csv`).

```csv
id,name,category,description,image_url,price:standard,price:Half,price:Full
,Masala Chai,Beverages,Assam tea brewed with ginger and cardamom,,40.00,,
,Paneer Tikka,Starters,Char-grilled cottage cheese with mint chutney,,,180.00,320.00
```

- One `price:<portion>` column per portion size; leave a cell empty when an item doesn't come in that portion. A plain `price` column means `standard`.
- Empty `id` → new item. An `id` of an item already on the menu → that item is updated (its prices are replaced by the row's prices).
- **Export CSV** downloads the menu's current items in the same format, so the easiest bulk edit is: export → edit in Excel / Google Sheets → import.
- Rows are checked in the browser first; rows with errors are listed and skipped. The valid rows are then sent in **one request** to `POST /menus/{id}/items/batch`, which saves them in a single transaction: if the server rejects any row, nothing is saved and the rejected rows are marked. Up to 1000 rows per import.

## Code layout

- `src/lib/api.ts` — typed API client and error handling
- `src/lib/menu-catalog.ts` — builds the menu list
- `src/app.tsx` — role-specific routes; `src/providers/auth-provider.tsx` — sign-in state
- `src/pages/` — one file per route
- `src/components/layout/`, `feedback/`, `restaurants/`, `menus/`, `users/` — app components
- `src/components/base/`, `application/`, `foundations/` — Untitled UI library components (add more with `npx untitledui@latest add <name>`)

`GET /menus` is restricted to admins. Captains can only access menus served at one of their allocated restaurants.
