# Backend

Common Django + Django Ninja backend serving multiple projects.

## Setup

```bash
cd backend
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
python manage.py makemigrations creator
python manage.py migrate
python manage.py seed_creator
python manage.py seed_english_app
python manage.py createsuperuser
python manage.py runserver
```

## API Docs

- Swagger UI: http://localhost:8000/api/docs
- Admin: http://localhost:8000/admin

## Creator Endpoints

| Method | URL | Auth | Description |
|--------|-----|------|-------------|
| POST | /api/creator/auth/register | No | Register user |
| POST | /api/creator/auth/login | No | Login, get token |
| GET | /api/creator/auth/me | Yes | Current user |
| POST | /api/creator/auth/logout | Yes | Logout, rotate token |
| GET | /api/creator/videos | No | List videos |
| GET | /api/creator/videos/{id} | No | Single video |
| POST | /api/creator/coins/recharge | Yes | Credit coins immediately for a recharge |
| POST | /api/creator/coins/recharge/{id}/reverse | Django staff session | Reverse an approved recharge |
| POST | /api/creator/purchases | Yes | Buy a video |
| GET | /api/creator/purchases | Yes | My purchases |

## English App Endpoints

| Method | URL | Auth | Description |
|--------|-----|------|-------------|
| POST | /api/english-app/auth/register | No | Register a learner |
| POST | /api/english-app/auth/login | No | Login and get a token |
| GET | /api/english-app/auth/me | Yes | Current learner profile |
| PATCH | /api/english-app/auth/level | Yes | Update the learner level |
| POST | /api/english-app/auth/logout | Yes | Rotate the learner token |
| GET | /api/english-app/levels | No | List beginner, medium, and expert levels |
| GET | /api/english-app/modules?level=beginner | No | List active modules, optionally filtered by level |
| GET | /api/english-app/modules/{id} | No | Get module details and active lessons |
| GET | /api/english-app/lessons/{id} | No | Get a lesson and exercises without correct answers |
| POST | /api/english-app/lessons/{id}/submit | Yes | Submit exercise answers and update XP/progress |
| GET | /api/english-app/progress | Yes | Get learner XP and level/module progress |

## Auth

Pass token in header: `Authorization: Bearer <token>`

Recharge amounts are credited at 1 coin per rupee. Transaction IDs are unique. A Django staff user can reverse an approved recharge by posting to `/api/creator/coins/recharge/{id}/reverse` with an optional JSON `reason`; the endpoint removes the credited coins and records the staff user, time, and reason. Reversal is rejected if the user's current balance is lower than the recharge amount.

## Adding a New Project

1. Create `projects/<project_name>/` with `models.py`, `api.py`, `schemas.py`, `admin.py`
2. Add `'projects.<project_name>'` to `INSTALLED_APPS` in `config/settings.py`
3. Add router in `config/urls.py`:
   ```python
   from projects.<project_name>.api import router as <project_name>_router
   api.add_router('/<project_name>/', <project_name>_router)
   ```
4. Run `python manage.py makemigrations <project_name> && python manage.py migrate`
