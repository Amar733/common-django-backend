# English Learning App — Backend Implementation Plan

Step-by-step blueprint for building the `english_app` backend inside this common Django + Django Ninja repository (`E:\django-common-backend\backend`), following the same patterns as `projects/creator`.

## Implementation Status

- [x] Step 1: Create the Django App Structure
- [x] Step 2: Register the App and API Router
- [x] Step 3: Create Data Models
- [x] Step 4: Define Ninja Schemas
- [x] Step 5: Implement Business Logic
- [x] Step 6: Implement API Endpoints
- [x] Step 7: Register Django Admin
- [x] Step 8: Create Seed Command
- [x] Step 9: Run Migrations and Seed Data
- [x] Step 10: Write & Run Automated Tests
- [x] Step 11: Update `README.md`
- [x] Step 12: Future Phase — Voice Interaction Backend Support

---

## Architecture & Conventions

- **Framework:** Django + Django Ninja (`config/urls.py` mounts project routers under `/api/`).
- **Shared Core Utilities:**
  - `core.auth.ProjectTokenAuth` for Bearer token authentication.
  - `core.response.success` and `core.response.error` for consistent JSON envelopes (`{success, message, data}`).
- **Important Python Naming Note:**
  - Python/Django package names cannot contain hyphens (`-`), so the Django app folder **must** be `projects/english_app/` (underscore), registered in `INSTALLED_APPS` as `'projects.english_app'`.
  - The API router can still be mounted at `/api/english-app/` in `config/urls.py`.
  - Keep `projects/english-app/plan.md` as documentation, or move it into `projects/english_app/` after implementation.

---

## [x] Step 1: Create the Django App Structure

Create the package at `projects/english_app/` with the following files:

```text
projects/english_app/
├── __init__.py
├── admin.py
├── api.py
├── models.py
├── schemas.py
├── services.py
├── tests.py
├── migrations/
│   └── __init__.py
└── management/
    ├── __init__.py
    └── commands/
        ├── __init__.py
        └── seed_english_app.py
```

---

## [x] Step 2: Register the App and API Router

1. **`config/settings.py`**
   - Add `'projects.english_app'` to `INSTALLED_APPS`.
2. **`config/urls.py`**
   - Import the router:
     ```python
     from projects.english_app.api import router as english_app_router
     ```
   - Mount it:
     ```python
     api.add_router('/english-app/', english_app_router)
     ```

---

## [x] Step 3: Create Data Models (`projects/english_app/models.py`)

Set `app_label = 'english_app'` inside every model's `class Meta`.

1. **`User`**
   - `id`: `UUIDField(primary_key=True, default=uuid.uuid4, editable=False)`
   - `first_name`: `CharField(max_length=100)`
   - `last_name`: `CharField(max_length=100)`
   - `mobile`: `CharField(max_length=10, unique=True)`
   - `current_level`: `CharField(max_length=20, choices=LEVEL_CHOICES, default='beginner')` (`beginner`, `medium`, `expert`)
   - `xp`: `PositiveIntegerField(default=0)`
   - `token`: `CharField(max_length=64, unique=True, blank=True)` (auto-generated on `save()` using `uuid.uuid4().hex + uuid.uuid4().hex`)
   - `created_at`: `DateTimeField(auto_now_add=True)`

2. **`Module`**
   - `LEVEL_CHOICES = [('beginner', 'Beginner'), ('medium', 'Medium'), ('expert', 'Expert')]`
   - `level`: `CharField(max_length=20, choices=LEVEL_CHOICES, db_index=True)`
   - `title`: `CharField(max_length=255)`
   - `slug`: `SlugField(max_length=255, unique=True)`
   - `description`: `TextField(blank=True)`
   - `order`: `PositiveIntegerField(default=1)`
   - `is_active`: `BooleanField(default=True)`
   - `created_at`: `DateTimeField(auto_now_add=True)`
   - `Meta`: `ordering = ['level', 'order', 'id']`

3. **`Lesson`**
   - `LESSON_TYPE_CHOICES = [('vocabulary', 'Vocabulary'), ('grammar', 'Grammar'), ('reading', 'Reading'), ('listening', 'Listening'), ('practice', 'Practice')]`
   - `module`: `ForeignKey(Module, on_delete=models.CASCADE, related_name='lessons')`
   - `title`: `CharField(max_length=255)`
   - `lesson_type`: `CharField(max_length=20, choices=LESSON_TYPE_CHOICES, default='grammar')`
   - `summary`: `TextField(blank=True)`
   - `content`: `JSONField(default=dict, blank=True)` (structured teaching payload: e.g. `{"explanation": "...", "examples": [...], "vocabulary": [...]}`)
   - `order`: `PositiveIntegerField(default=1)`
   - `xp_reward`: `PositiveIntegerField(default=10)`
   - `is_active`: `BooleanField(default=True)`
   - `created_at`: `DateTimeField(auto_now_add=True)`
   - `Meta`: `ordering = ['order', 'id']`

4. **`Exercise`** (Quiz / practice questions inside a lesson)
   - `QUESTION_TYPE_CHOICES = [('mcq', 'Multiple Choice'), ('fill_blank', 'Fill in the Blank')]`
   - `lesson`: `ForeignKey(Lesson, on_delete=models.CASCADE, related_name='exercises')`
   - `question_type`: `CharField(max_length=20, choices=QUESTION_TYPE_CHOICES, default='mcq')`
   - `prompt`: `TextField()`
   - `options`: `JSONField(default=list, blank=True)` (list of choice strings for `mcq`)
   - `correct_answer`: `CharField(max_length=255)`
   - `explanation`: `TextField(blank=True)`
   - `order`: `PositiveIntegerField(default=1)`
   - `Meta`: `ordering = ['order', 'id']`

5. **`UserLessonProgress`**
   - `user`: `ForeignKey(User, on_delete=models.CASCADE, related_name='lesson_progress')`
   - `lesson`: `ForeignKey(Lesson, on_delete=models.CASCADE, related_name='user_progress')`
   - `is_completed`: `BooleanField(default=False)`
   - `best_score`: `PositiveIntegerField(default=0)` (percentage `0..100`)
   - `last_score`: `PositiveIntegerField(default=0)`
   - `attempts`: `PositiveIntegerField(default=0)`
   - `completed_at`: `DateTimeField(null=True, blank=True)`
   - `updated_at`: `DateTimeField(auto_now=True)`
   - `Meta`: `unique_together = ('user', 'lesson')`

---

## [x] Step 4: Define Ninja Schemas (`projects/english_app/schemas.py`)

Define input validation schemas:
- `RegisterIn`: `first_name: str`, `last_name: str`, `mobile: str`, `current_level: str = 'beginner'`
- `LoginIn`: `mobile: str`
- `UpdateLevelIn`: `current_level: str`
- `AnswerIn`: `exercise_id: int`, `answer: str`
- `LessonSubmitIn`: `answers: list[AnswerIn] = []`

---

## [x] Step 5: Implement Business Logic (`projects/english_app/services.py`)

Keep grading, XP awarding, and progress aggregation cleanly separated from routing:

1. **Constants & Validation**
   - `VALID_LEVELS = ('beginner', 'medium', 'expert')`
   - Helper to validate `current_level` and return clear errors on invalid input.

2. **`submit_lesson_answers(user, lesson, answers)`** (wrapped in `@transaction.atomic`)
   - Fetch active exercises for `lesson`.
   - If the lesson has exercises:
     - Validate that submitted `exercise_id`s belong to `lesson` (or handle missing answers as incorrect).
     - Compare answers case-insensitively with `.strip().lower()`.
     - Compute `correct_count`, `total_questions`, and percentage `score` (`0..100`).
     - Build per-exercise feedback list: `{exercise_id, is_correct, user_answer, correct_answer, explanation}`.
     - Mark lesson completed when submitted (or when `score >= 60`, configurable—document clearly; marking completed on `score >= 60` or on submission when no exercises exist is recommended).
   - If the lesson has **0 exercises** (pure reading/theory lesson):
     - Mark `is_completed = True` with `score = 100`.
   - Upsert `UserLessonProgress` (`select_for_update()` or `get_or_create` inside atomic block):
     - Increment `attempts`.
     - Update `last_score` and `best_score = max(best_score, score)`.
     - Award `lesson.xp_reward` via `User.objects.filter(pk=user.pk).update(xp=F('xp') + lesson.xp_reward)` **only the first time** `is_completed` transitions from `False` to `True` (prevents duplicate XP on retries).
   - Refresh `user.xp` and return `{lesson_id, score, passed, xp_awarded, total_xp, is_completed, results}`.

3. **`get_level_summaries(user=None)` & `get_user_progress(user)`**
   - Aggregate active modules & lessons grouped by `beginner`, `medium`, `expert`.
   - If `user` is provided, include `completed_lessons`, `total_lessons`, `completion_percent`, and `completed_modules` per level.

---

## [x] Step 6: Implement API Endpoints (`projects/english_app/api.py`)

Create `router = Router(tags=['English App'])` and `auth = ProjectTokenAuth(User)`.

### Auth Endpoints
- `POST /auth/register` (`auth=None`, 201 / 400)
  - Validate 10-digit `mobile`, unique `mobile`, and `current_level` in `('beginner', 'medium', 'expert')`.
  - Create user and return `{'token': user.token, 'user': ...}`.
- `POST /auth/login` (`auth=None`, 200 / 400)
  - Look up by `mobile`, return `{'token': user.token, 'user': ...}`.
- `GET /auth/me` (`auth=auth`, 200)
  - Return current learner profile (`id`, `first_name`, `last_name`, `mobile`, `current_level`, `xp`, `created_at`).
- `PATCH /auth/level` (`auth=auth`, 200 / 400)
  - Validate and update `request.project_user.current_level`.
- `POST /auth/logout` (`auth=auth`, 200)
  - Rotate `user.token = uuid.uuid4().hex + uuid.uuid4().hex` and save.

### Curriculum Endpoints
- `GET /levels` (`auth=None`, 200)
  - Return `beginner`, `medium`, and `expert` levels in order with descriptions and module/lesson counts.
- `GET /modules` (`auth=None`, 200 / 400)
  - Optional query param `level: str = None` (`beginner`, `medium`, `expert`).
  - Filter `Module.objects.filter(is_active=True)` (and by `level` if given; return 400 if invalid level).
  - Return modules ordered by `level` order and `order` with lesson counts.
- `GET /modules/{module_id}` (`auth=None`, 200 / 404)
  - Return module details and ordered active lessons.
  - Optional helper: if `Authorization: Bearer <token>` is present and valid, attach `is_completed` and `best_score` to each lesson.
- `GET /lessons/{lesson_id}` (`auth=None`, 200 / 404)
  - Return lesson details (`title`, `lesson_type`, `summary`, `content`, `xp_reward`) and ordered `exercises` (`id`, `question_type`, `prompt`, `options`, `order`).
  - **Do not** include `correct_answer` in this endpoint so learners cannot cheat before submitting.

### Learning & Progress Endpoints
- `POST /lessons/{lesson_id}/submit` (`auth=auth`, 200 / 400 / 404)
  - Calls `submit_lesson_answers(request.project_user, lesson, payload.answers)` and returns score, explanations, completion status, and XP earned.
- `GET /progress` (`auth=auth`, 200)
  - Returns overall learner XP, `current_level`, total completed lessons, and breakdown across `beginner`, `medium`, and `expert` plus per-module progress.

---

## [x] Step 7: Register Django Admin (`projects/english_app/admin.py`)

- Register `User`, `Module`, `Lesson`, `Exercise`, and `UserLessonProgress`.
- Add `ExerciseInline` (`admin.TabularInline`) on `LessonAdmin` and `LessonInline` on `ModuleAdmin` so content authors can manage modules, lessons, and quizzes easily in `/admin`.
- Mark `User.id`, `User.token`, `User.created_at`, and `UserLessonProgress.completed_at` / `updated_at` as `readonly_fields`.

---

## [x] Step 8: Create Seed Command (`projects/english_app/management/commands/seed_english_app.py`)

Create an idempotent management command (`update_or_create` / `get_or_create` keyed by `Module.slug` and lesson/exercise order) that seeds starter content across all three levels:

1. **Beginner (`beginner`)**
   - Module 1: *Greetings & Everyday Basics* (`greetings-everyday-basics`)
     - Lesson 1 (Vocabulary): Common Greetings & Polite Phrases + 2–3 MCQ/fill-in-blank exercises
     - Lesson 2 (Grammar): Subject Pronouns & "To Be" (`am`, `is`, `are`) + 2–3 exercises
   - Module 2: *Daily Routine & Simple Present* (`daily-routine-simple-present`)
     - Lesson 1 (Grammar): Simple Present Tense + 2–3 exercises
     - Lesson 2 (Reading): A Day in the Life + 2–3 comprehension exercises

2. **Medium (`medium`)**
   - Module 1: *Past & Future Storytelling* (`past-future-storytelling`)
     - Lesson 1 (Grammar): Simple Past vs. Present Perfect + 2–3 exercises
     - Lesson 2 (Practice): Talking About Weekend Plans (`going to` vs `will`) + 2–3 exercises
   - Module 2: *Workplace & Travel Communication* (`workplace-travel-communication`)
     - Lesson 1 (Vocabulary): Office & Meeting Expressions + 2–3 exercises
     - Lesson 2 (Reading): Polite Requests & Email Etiquette + 2–3 exercises

3. **Expert (`expert`)**
   - Module 1: *Idioms, Phrasal Verbs & Nuance* (`idioms-phrasal-verbs-nuance`)
     - Lesson 1 (Vocabulary): High-Impact Phrasal Verbs + 2–3 exercises
     - Lesson 2 (Grammar): Conditionals & Subjunctive Mood + 2–3 exercises
   - Module 2: *Persuasive & Executive Communication* (`persuasive-executive-communication`)
     - Lesson 1 (Reading): Structuring Arguments & Tone + 2–3 exercises
     - Lesson 2 (Practice): Hedging, Diplomacy & Precision + 2–3 exercises

---

## [x] Step 9: Run Migrations and Seed Data

From `E:\django-common-backend\backend` (with `venv` activated):

```bash
python manage.py makemigrations english_app
python manage.py migrate
python manage.py seed_english_app
```

---

## [x] Step 10: Write & Run Automated Tests (`projects/english_app/tests.py`)

Cover at minimum:
1. **Auth flow:** Register with valid/invalid mobile and level, login, `GET /auth/me`, `PATCH /auth/level`, logout rotates token (old token returns `401`).
2. **Curriculum browsing:** `GET /levels`, `GET /modules?level=beginner|medium|expert`, `GET /modules/{id}`, `GET /lessons/{id}` (verify `correct_answer` is **not** exposed).
3. **Quiz submission & XP rules:**
   - Submitting correct answers marks lesson completed and awards `xp_reward`.
   - Re-submitting the same completed lesson updates `attempts` / `best_score` **without** awarding duplicate XP.
   - Submitting invalid `exercise_id` returns `400`.
4. **Progress summary:** `GET /progress` accurately reflects completed counts and percentages across `beginner`, `medium`, and `expert`.

Run tests with:

```bash
python manage.py test projects.english_app
```

Verify Swagger UI loads cleanly at `http://localhost:8000/api/docs` with the **English App** tag.

---

## [x] Step 11: Update `README.md`

Add an **English App Endpoints** table and setup/seed command (`python manage.py seed_english_app`) to `E:\django-common-backend\backend\README.md`.

---

## [ ] Step 12: Future Phase — Voice Interaction Backend Support

When adding server-side voice grading and AI conversation practice (matching `react-native.md` Step 9):

1. **Extend `models.py` (with a new migration):**
   - Add `'speaking'` to `QUESTION_TYPE_CHOICES` (currently `'mcq'` and `'fill_blank'`).
   - Optionally store `audio_url` / `phonetic` / `speak_target` inside `Lesson.content` or `Exercise`.
2. **Add Voice Endpoints (`api.py` & `services.py`):**
   - `POST /api/english-app/exercises/{exercise_id}/speak` (`auth=auth`):
     - Accept uploaded audio file (`multipart/form-data`) or client transcript.
     - Transcribe audio server-side via a Speech-to-Text provider (e.g., Whisper / Gemini / Azure Speech) using keys from `.env`.
     - Compare normalized transcript against `exercise.correct_answer`, compute word-level `accuracy_score`, `missing_words`, `passed`, and update `UserLessonProgress` / award XP once.
   - `POST /api/english-app/voice/chat` (`auth=auth`):
     - Accept learner audio + `scenario` + recent turns; transcribe and generate a level-appropriate response (`user.current_level`) with brief grammar feedback and optional TTS audio URL.
3. **Seed & Test:**
   - Add `'listening'` and `'speaking'` exercises in `seed_english_app.py` across `beginner`, `medium`, and `expert`, plus mocked unit tests in `tests.py` for `/exercises/{id}/speak` and `/voice/chat`.
