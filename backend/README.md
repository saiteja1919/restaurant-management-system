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


## Expense corrections

`PUT /expense-reports/{id}` edits In review expenses or resubmits rejected ones. Admins can correct any report in these states; captains are limited to their own submissions. Startup creates `expense_edits` for account-attributed before/after history. Original submission attribution is preserved. See [expense reports](../features/expenses.md).
