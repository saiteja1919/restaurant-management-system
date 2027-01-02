# Sales analytics

Admins open **Sales Analytics** to report on one restaurant or all restaurants. The
page defaults to all restaurants, the last 30 days including today, and daily
grouping. Date filters include both dates in Asia/Kolkata. Weeks start Monday and
months follow the calendar. A partial period includes only dates inside the filter.

## Report rules

- Sales are finalized bill amounts after discounts and including packaging and
  delivery charges. Unpaid and zero-value finalized bills count in bill count
  and average bill value. Open and abandoned orders are excluded.
- Collections use recorded payments, including each actual method of a split
  payment, grouped by the bill's checkout date as in Accounting. Outstanding
  is billed sales minus collections. Payment shares use collected amounts.
- Trends show checkout-date sales and bill counts with zero-filled buckets.
  Peak hours count the opening hour of orders in the finalized checkout cohort.
- Item rankings use units and saved unit prices from non-removed order lines,
  before discounts and charges. Top and slow rankings each show up to ten
  items with sales. The zero-sales list uses current sellable menus and
  combines shared items by ID. It describes current availability, which can
  differ from availability during the selected period.
- Table usage counts finalized dine-in bills by restaurant and final table,
  using the current name or table number.
- Customer keys use a normalized phone, with normalized email as fallback.
  For Indian numbers, the local and +91 forms match. Names alone never identify
  customers. A bill is one visit, and repeat customers have two or more visits
  in the filtered cohort. Billed spend includes pending bills. Show coverage,
  average visits, and a paginated customer list with masked contacts.
- Legacy finalized bills without checkout timestamps are counted in a notice
  for their restaurant scope and excluded from dated metrics.

## API and presentation

`GET /sales-analytics` requires admin access and takes `start_date`, `end_date`,
`group_by=day|week|month`, and optional `restaurant_id`. Amounts are exact rupee
strings, calculated in integer paise. The API accepts up to 366 trend buckets.
Select a coarser grouping when reporting over a longer range. Charts animate on data changes, respect
reduced motion, and expose exact values to touch and keyboard users.

The local demo uses a separate SQLite database with fictional restaurants, menu
items, customers, and orders. See the [acceptance scenarios](../backend/tests/sales_analytics.feature).

### Run the demo locally

Run `python seed_sales_demo.py` from `backend` with its environment activated,
and choose a password for `sales-demo`. The script creates `sales-demo.sqlite3`
next to itself and reuses that file on subsequent runs. Start the demo backend
from `backend` using an independent signing secret.

```sh
JWT_SECRET="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')" \
  DATABASE_URL=sqlite:///sales-demo.sqlite3 uvicorn main:app --port 8001
```

From `frontend`, start a second local Vite instance.

```sh
API_PROXY_TARGET=http://127.0.0.1:8001 npm run dev -- --port 5174 --strictPort --bypass-lock
```

Open `http://127.0.0.1:5174/sales-analytics` and sign in as `sales-demo`.
Choose a date range including the past 45 days to see the full dataset.
