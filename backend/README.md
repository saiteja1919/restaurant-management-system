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

## Menu image uploads (Cloudinary)

Create a Cloudinary account and copy the cloud name, API key, and API secret from its product environment credentials. Set `CLOUDINARY_CLOUD_NAME`, `CLOUDINARY_API_KEY`, and `CLOUDINARY_API_SECRET` in `backend/.env` or the backend process environment and restart the backend. See `.env.example`; existing process environment values take precedence. Keep the API secret out of the frontend and source control. No unsigned upload preset is needed.

Admins can upload JPG, PNG, and WebP photos in Add/Edit item. The browser uploads directly using server-signed fixed parameters; the database stores the returned HTTPS URL. Uploads are resized to at most 1600 × 1600 pixels. The UI accepts up to 5 MB per image; configure a signed Cloudinary upload preset/account policy if a provider-enforced size cap is needed.

For CSV imports, upload photos in the import dialog first, then put their exact filenames in `image_url` (for example `paneer.jpg`). Choose the CSV afterward and review before saving. Existing hosted URLs continue to work and are not copied to Cloudinary. Filenames must be unique within an import. A missing filename blocks preview. Successfully uploaded images remain in Cloudinary if the form is cancelled or the image is replaced; cleanup is manual in the Cloudinary media library. This release stores URLs and does not automatically delete shared assets.
