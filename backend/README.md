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
