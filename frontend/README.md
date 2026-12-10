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
node --test tests/table-billing.test.mjs
```

## Screens

| Route | What it does | API used |
|---|---|---|
| `/` | Dashboard: totals, recent restaurants, setup checklist | `GET /restaurants`, `GET /restaurants/{id}/menus` |
| `/restaurants` | Searchable restaurant table, add-restaurant modal | `GET /restaurants`, `POST /restaurants` |
| `/restaurants/:id` | Restaurant profile, assigned menus, assign / create-and-assign menu | `GET /restaurants/{id}`, `GET /restaurants/{id}/menus`, `POST /menus`, `POST /restaurants/{id}/menus/{menu_id}` |
| `/restaurants/:id/tables` | Table grid for a restaurant, with occupied tables and unpaid checkouts | `GET /restaurants/{id}/tables/orders/current` |
| `/restaurants/:id/tables/:table` | Draft and manage a table order, transfer or abandon it, finalize its bill, and record payment | [Dine-in order and billing APIs](../features/orders.md#fastapi-endpoints) |
| `/menus` | Menu catalog with item count, brand and where each menu is served | `GET /restaurants/{id}/menus`, `GET /menus/{id}`, `POST /menus` |
| `/menus/:id` | Menu items grouped by category; add / edit items with portion prices; CSV import & export | `GET /menus/{id}`, `POST /menus/{id}/items`, `PATCH /menu-items/{id}`, `POST /menus/{id}/items/batch` |
| `/staff` | Users, roles and restaurant allocation (admin) | `GET /users`, `POST /users`, `PATCH /users/{id}` |

Signed-out visitors see the sign-in page. Captains can access tables and billing at their allocated restaurants. Restaurant, menu, and staff administration use the admin role.

Validation errors from FastAPI (422) are shown next to the matching form field.

## Bulk menu items (CSV)

On a menu's page, **Import CSV** adds or updates many items at once. **Create / edit CSV** lets you choose portion sizes (Half, 30 ml, 1 L, or any name you type) and downloads a template with a price column for each; the last choice is remembered in the browser. It can also open an existing CSV to add or remove portion columns while keeping its rows. A default food template is in [`public/menu-items-template.csv`](public/menu-items-template.csv) (also served at `/menu-items-template.csv`).

```csv
id,name,category,description,image_url,price:standard,price:Half,price:Full
,Masala Chai,Beverages,Assam tea brewed with ginger and cardamom,,40.00,,
,Paneer Tikka,Starters,Char-grilled cottage cheese with mint chutney,,,180.00,320.00
```

- One `price:<portion>` column per portion size, with any name (`price:30 ml`, `price:1 L`). Add as many as you need; leave a cell empty when an item doesn't come in that portion. A plain `price` column means `standard`. Other unknown columns that contain data are reported as errors, not ignored.
- Empty `id` → new item. An `id` of an item already on the menu → that item is updated (its prices are replaced by the row's prices).
- Include only the items you want to add or update. Items left out of the file stay on the menu.
- The preview compares each row that has an `id` with the saved item. Changed rows are marked **Update**, listed first and show old → new values; rows with no differences are marked **No change**, listed last and not sent to the API. `40` and `40.00` count as the same price.
- A new row with the same name and category (ignoring case and extra spaces) as an item on the menu, or as an earlier row, is skipped. The API applies the same rule.
- **Export CSV** downloads the menu's current items in the same format, so the easiest bulk edit is: export → edit in Excel / Google Sheets → import.
- Rows are checked in the browser first; rows with errors can be fixed in the preview table (name, category and prices), and any still showing an error are skipped. Fixes apply to the import only; the CSV file itself is not changed. The new and changed rows are then sent in **one request** to `POST /menus/{id}/items/batch`, which saves them in a single transaction: if the server rejects any row, nothing is saved, and the rejected rows are marked and can be fixed and sent again. Up to 1000 rows per import.

## Code layout

- `src/lib/api.ts` — typed API client and error handling
- `src/lib/menu-catalog.ts` — builds the menu list
- `src/app.tsx` — role-specific routes; `src/providers/auth-provider.tsx` — sign-in state
- `src/pages/` — one file per route
- `src/components/layout/`, `feedback/`, `restaurants/`, `menus/`, `users/` — app components
- `src/components/base/`, `application/`, `foundations/` — Untitled UI library components (add more with `npx untitledui@latest add <name>`)

`GET /menus` is restricted to admins. Captains can only access menus served at one of their allocated restaurants.
