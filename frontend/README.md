# Frontend — Sendha Namak

App branding is configured in `src/config/branding.json`. Change `name` there to rename the login page, navigation, and browser tab together. For a deployment-specific name, set `VITE_APP_NAME="Your restaurant name"` in `frontend/.env.local`, then restart Vite (or rebuild for production).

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
npm test           # all frontend tests
npm run build      # type-check + production build into dist/
```

Run `npm test` and `npm run build` before pushing. `npm test` runs three suites that can also be run separately.

- `npm run test:csv` — the menu CSV Gherkin scenarios (Cucumber).
- `npm run test:menu-photos` — the menu item photo Gherkin scenarios (Cucumber).
- `npm run test:unit` — the Node tests (`tests/*.test.mjs`): menu item removal, restaurant menu removal and table billing.

The Cucumber scenarios run on Node.js 22, 24, or 26 and newer. The scenarios and JavaScript step definitions live together in [`tests/`](tests/).

## Screens

| Route | What it does | API used |
|---|---|---|
| `/` | Dashboard: totals, recent restaurants, setup checklist | `GET /restaurants`, `GET /restaurants/{id}/menus` |
| `/orders` | Find and reopen saved orders across all accessible locations or filter by location, type, and status | `GET /restaurants`, `GET /orders`, `GET /restaurants/{id}/orders` |
| `/restaurants` | Searchable restaurant table, add-restaurant modal | `GET /restaurants`, `POST /restaurants` |
| `/restaurants/:id` | Restaurant profile, assigned menus, assign / create-and-assign menu | `GET /restaurants/{id}`, `GET /restaurants/{id}/menus`, `POST /menus`, `POST /restaurants/{id}/menus/{menu_id}` |
| `/restaurants/:id/tables` | Table grid for a restaurant, with occupied tables and unpaid checkouts | `GET /restaurants/{id}/tables/orders/current` |
| `/restaurants/:id/tables/:table` | Draft and manage a table order, transfer or abandon it, finalize its bill, and record payment. Items come from every menu served at the restaurant, as that restaurant sells them; with several menus, each category shows its menu name and a menu filter appears. Out-of-stock items are labelled and cannot be added; staff can mark items out of stock and back in stock here | `GET /restaurants/{id}/menu-items`, `PUT /restaurants/{id}/menu-items/{item_id}/status`, [dine-in order and billing APIs](../features/orders.md#fastapi-endpoints) |
| `/restaurants/:id/takeaway` | Start a takeaway order or find either order type by invoice number at this location | [Order APIs](../features/orders.md#fastapi-endpoints) |
| `/restaurants/:id/takeaway/:orderId` | Edit items and customer details, apply a promo code, abandon the order, finalize its bill, and record payment | [Order and billing APIs](../features/orders.md#fastapi-endpoints) |
| `/menus` | Menu catalog with item count, brand and where each menu is served | `GET /restaurants/{id}/menus`, `GET /menus/{id}`, `POST /menus` |
| `/menus/:id` | Menu items grouped by category; add / edit items with portion prices; CSV import & export. The **Show** dropdown has *Default menu* (the menu as uploaded, chosen when you come from the Menus tab) and each restaurant serving the menu (chosen when you come from that restaurant). On the default menu, **Add item**, **Edit** and **Remove** ask where to apply: all restaurants, or the restaurants you tick plus *Default menu (template only)*. At a restaurant, **Edit** and **Remove** apply to that restaurant only and ask nothing; Edit there can add portions sold only at that restaurant (the default menu's portions stay fixed); **Add item** still asks, starting with that restaurant. For all restaurants, Add and Edit show a table of each restaurant's prices to set in the same save, and Remove lists what each charges. Ticking the default menu in Edit changes the menu while unticked restaurants keep what they sell; in Remove it takes the item off the default menu (listed as *Off the default menu*, with *Put back on default menu*) while restaurants that have it keep selling it. New items always go on the default menu. At a restaurant each item has an Available / Out of stock / Discontinued state, and items discontinued there move to the *Discontinued items* list at the end with *Make available* | `GET /menus/{id}`, `POST /menus/{id}/items`, `PATCH /menu-items/{id}`, `POST /menus/{id}/items/batch`, `GET /restaurants/{id}/menu-items`, `PUT /menu-items/{id}/restaurants`, `PUT /menu-items/{id}/restaurants/status`, `PUT /restaurants/{id}/menu-items/{item_id}/status` |
| `/staff` | Users, roles and restaurant allocation (admin) | `GET /users`, `POST /users`, `PATCH /users/{id}` |

Signed-out visitors see the sign-in page. Captains can access tables and billing at their allocated restaurants, and can mark items out of stock and back in stock there. Restaurant, menu, and staff administration use the admin role.

Validation errors from FastAPI (422) are shown next to the matching form field.

## Bulk menu items (CSV)

On a menu's page, **Import CSV** adds or updates many items at once. **Create / edit CSV** lets you choose portion sizes (Half, 30 ml, 1 L, or any name you type) and downloads an empty template with a price column for each. The browser remembers the last choice. It can also open an existing CSV to add or remove portion columns while keeping its rows. A default food template is in [`public/menu-items-template.csv`](public/menu-items-template.csv) (also served at `/menu-items-template.csv`).

Example of a filled template.

```csv
name,category,description,image_url,price:standard,price:Half,price:Full
Masala Chai,Beverages,Assam tea brewed with ginger and cardamom,,40.00,,
Paneer Tikka,Starters,Char-grilled cottage cheese with mint chutney,,,180.00,320.00
```

- One `price:<portion>` column per portion size, with any name (`price:30 ml`, `price:1 L`). Add as many as you need; leave a cell empty when an item doesn't come in that portion. A plain `price` column means `standard`. Other unknown columns that contain data are reported as errors, not ignored.
- The importer matches an item on the selected menu by name and category, ignoring case and extra spaces. A new name or category creates a new item. Rename an existing item or move it to a new category in the menu editor.
- Updates replace the item's portion prices with the row's prices. Omit `description` or `image_url` to keep the saved value, or include an empty cell to clear it.
- Include only the items you want to add or update. Items left out of the file stay on the menu.
- The preview shows changes to matched items under **Update**. It labels matching rows with no differences **No change** and leaves them out of the save. `40` and `40.00` count as the same price.
- Use one row per name and category. If multiple saved items share that pair, the preview flags the row so it can be resolved before saving.
- **Export CSV** downloads the menu's current items in the same format, so the easiest bulk edit is: export → edit in Excel / Google Sheets → import. When restaurants serve the menu, it opens a list: *Default menu* exports the menu as uploaded, and a restaurant exports the items it sells with its own names and prices.
- **Import CSV** asks where the rows apply: *All restaurants on this menu* (the menu and every restaurant change; restaurants' own changes to the edited details are replaced), or *Only the restaurants I choose*, with *Default menu (template only)* and each restaurant to tick. Chosen restaurants get the rows' values and new items are sold only there. Ticking only *Default menu* changes the menu while every restaurant keeps selling items as before, and new items start discontinued everywhere. Rows match items by the menu's names and by the chosen restaurants' own names.
- Rows are checked in the browser first; rows with errors can be fixed in the preview table (name, category and prices), and any still showing an error are skipped. Fixes apply to the import only; the CSV file itself is not changed. The new and changed rows are then sent in **one request** to `POST /menus/{id}/items/batch`, which saves them in a single transaction: if the server rejects any row, nothing is saved, and the rejected rows are marked and can be fixed and sent again. Up to 1000 rows per import.

## Code layout

- `src/lib/api.ts` — typed API client and error handling
- `src/lib/menu-catalog.ts` — builds the menu list
- `src/app.tsx` — role-specific routes; `src/providers/auth-provider.tsx` — sign-in state
- `src/pages/` — one file per route
- `src/components/layout/`, `feedback/`, `restaurants/`, `menus/`, `users/` — app components
- `src/components/base/`, `application/`, `foundations/` — Untitled UI library components (add more with `npx untitledui@latest add <name>`)

`GET /menus` is restricted to admins. Captains can only access menus served at one of their allocated restaurants.


## Direct Bluetooth bill and receipt printing

Direct printing on Android requires Chrome 138 or newer, an HTTPS origin (or `localhost` for development), and a paired 58 mm ESC/POS printer that exposes the standard Bluetooth Classic Serial Port Profile. The print layout uses a 48 mm printable area. [Chrome Web Serial support](https://developer.chrome.com/release-notes/138#web_serial_over_bluetooth_on_android)

1. Pair the printer in Android Bluetooth settings.
2. Open a finalized bill or paid receipt and tap **Print via Bluetooth (58 mm)**. Select the printer in Chrome's device picker. The app remembers the selection while the page stays open. Use **Change Bluetooth printer** to choose another device.
3. For UAT, print a regular bill and a longer bill with a discount and a long item name. Check that item names wrap, both edges fit, and each line amount, the rupee symbol, the discount, and the final total are readable.

**Print bill** and **Print receipt** open the system print dialog. To test direct printing against a local dev server from the phone, forward device port `5173` to `127.0.0.1:5173` over USB and open `http://localhost:5173` in Android Chrome. [Chrome USB port forwarding](https://developer.chrome.com/docs/devtools/remote-debugging/local-server)

## Billing completion and expenses

After a successful payment, dine-in returns to the location's tables and takeaway returns to a fresh bill. Open the paid bill from Orders to reprint it.

Log expense requires the person name, records the signed-in account separately, and accepts an optional JPG, PNG, or WebP receipt photo. Photos are compressed to at most 250 KB, stored as authenticated Cloudinary assets, and kept until manually removed. Viewing obtains a five-minute URL after an access check. Expand an expense to view or remove its photo. For In review reports use **Edit expense**; for rejected reports, an admin or the submitting account uses **Edit and resubmit** to correct the same expense and return it to review. See [expenses](../features/expenses.md).

If a supplied receipt fails to upload, the expense details are still saved. The form confirms the save and displays the upload error only in the receipt section, retaining the selected photo for **Retry receipt upload**. **Done** or closing the form keeps the saved expense without submitting it again. Staff can also expand the saved expense later and use **Attach receipt photo** or **Replace receipt photo**; after closing the form, they must select the photo again. Receipt-only uploads preserve the report values and review status, and failed replacements keep the existing photo. There is no temporary local save or automatic upload retry.
