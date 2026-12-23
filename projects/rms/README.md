# Foodu RMS Backend (Django Ninja + MongoDB)

Python REST API built with **Django + Django Ninja + PyMongo**, designed as a wire-compatible backend for `source/` (Next.js) and `admin/` (React + Vite) sharing the `foodu_saas` MongoDB database.

## Setup

1. Activate the virtual environment:
   ```powershell
   .\.venv\Scripts\Activate.ps1
   ```
2. Configure `.env` (copied from `.env.example`):
   - Ensure `JWT_SECRET` matches `source/.env.local` so Next.js Edge middleware verifies `foodu_session` cookies.
   - Ensure `MONGODB_URI` and `MONGODB_DB_NAME` point to your MongoDB instance (`foodu_saas`).

## Seed Data

```powershell
python manage.py seed_admin
python manage.py seed_admin --email admin@example.com --password "StrongPassword123" --name "Super Admin"
python manage.py seed_demo
```

## Run Server

```powershell
python manage.py runserver 0.0.0.0:5001
```
(Or ASGI with Uvicorn: `uvicorn rms_project.asgi:application --host 0.0.0.0 --port 5001 --reload`)

- Health check: `GET http://localhost:5001/api/health`
- Interactive Swagger docs: `http://localhost:5001/api/docs`

## Run Tests

```powershell
pytest -v
```
