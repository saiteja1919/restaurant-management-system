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
| `/menus` | Menu catalog with brand and where each menu is served | `GET /restaurants/{id}/menus`, `POST /menus` |

Validation errors from FastAPI (422) are shown next to the matching form field.

## Code layout

- `src/lib/api.ts` — typed API client and error handling
- `src/lib/menu-catalog.ts` — builds the menu list (see note below)
- `src/pages/` — one file per route
- `src/components/layout/`, `feedback/`, `restaurants/`, `menus/` — app components
- `src/components/base/`, `application/`, `foundations/` — Untitled UI library components (add more with `npx untitledui@latest add <name>`)

**Note:** the backend has no `GET /menus` endpoint yet, so the menu catalog is assembled from each restaurant's assigned menus plus unassigned menus created in the current browser (kept in `localStorage`). Adding `GET /menus` to the backend would let `menu-catalog.ts` use it directly.
