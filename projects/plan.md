# English Learning App — Step-by-Step Improvement Plan

Scope:
- Backend: `E:\django-common-backend\backend\projects\english_app`
- Frontend: `E:\django-common-backend\native-eng-app`

---

## Current Baseline

- **Curriculum volume** (`management/commands/seed_english_app.py`):
  - **6 modules** (2 Beginner, 2 Medium, 2 Expert)
  - **12 lessons** (4 per level; `0` actual `listening` lessons)
  - **37 exercises** (31 MCQ/fill-blank, 3 listening, 3 speaking — all 6 audio exercises reuse *"Good communication builds confidence."*)
- **Known gaps & bugs**:
  - `PATCH /auth/level` in `api.py` rejects any `current_level != 'beginner'` unconditionally before checking `is_unlocked`.
  - Reading lessons have no real `passage` text (only 1–2 short `examples` strings).
  - All seeded `fill_blank` exercises supply `options`, turning them into button-tap MCQs instead of typed recall.
  - Seed command matches lessons/exercises by `(module, order)` and `(lesson, order)`, so reordering corrupts existing rows and user progress.
  - `create_voice_chat_reply` in `services.py` returns the same static string per level and ignores `transcript` and `turns`.
  - No wrong-answer retry queue, no streaks, no mistake review, no flashcards, and no curated voice-practice scenarios.
  - `src/app/lesson/[id].tsx` is 729 lines and should be split before adding new exercise types.
  - Login uses mobile number only (no OTP/PIN verification).

---

## Phase 1 — Foundation, Bug Fixes & JSON Seed Pipeline

Goal: Fix existing bugs and make curriculum authoring safe, repeatable, and scalable.

1. **Fix `PATCH /auth/level` (`backend/projects/english_app/api.py`)**
   - Remove the premature `if payload.current_level != 'beginner': return 400, ...` guard.
   - Rely on `unlock_state['levels'][payload.current_level]['is_unlocked']` so learners can switch between unlocked levels freely while still blocking locked levels.
   - Keep the beginner-only restriction on `POST /auth/register`.
   - Add regression tests in `tests.py`: unlock Medium → switch to Beginner → switch back to Medium (200), try Expert (400).

2. **Harden curriculum models (`models.py` + new migration)**
   - Add stable `code` (`SlugField` / `CharField`, unique) to `Lesson` and `Exercise` (nullable first or backfilled in migration, then unique) so seeding never relies on `order`.
   - Add `accepted_answers` (`JSONField(default=list, blank=True)`) to `Exercise` so typed `fill_blank`, `listening`, and `speaking` items can accept valid synonyms/contractions (e.g., `"I'm"` and `"I am"`).
   - Register the new fields in `admin.py` and keep `schemas.py`/API responses hiding `correct_answer` and `accepted_answers` from `GET /lessons/{id}`.

3. **Move seed data out of Python into JSON files**
   - Create `backend/projects/english_app/seed_data/`:
     - `beginner.json`
     - `medium.json`
     - `expert.json`
   - Define a clean JSON schema per module → lesson → exercises:
     - `lesson.content`: support `explanation`, `examples`, `passage` (reading text), `dialogue` (`[{ speaker, line }]`), `vocabulary` (`[{ term, meaning, example, hint? }]`), and `tips`.
     - `exercise`: include `code`, `question_type`, `prompt`, `options`, `correct_answer`, `accepted_answers`, `explanation`, `speech_text` (optional explicit override for TTS), `metadata` (for future word-order / matching types).
   - Update `management/commands/seed_english_app.py`:
     - Load all JSON files in level order.
     - Upsert using `Module.slug`, `Lesson.code`, and `Exercise.code`.
     - Add a `--dry-run` / validation check ensuring every `mcq` includes `correct_answer` in `options`, every lesson has unique codes, and all required fields exist.
     - Scale `xp_reward` by level/difficulty (`beginner`: 10–15, `medium`: 15–20, `expert`: 20–25).

4. **Update grading for `accepted_answers` (`services.py`)**
   - Update `grade_exercise_answer()` to accept case-insensitive trimmed matches against `correct_answer` or any item in `accepted_answers`.
   - For `listening` and `speaking`, take the best `grade_speech()` accuracy score across `correct_answer` and `accepted_answers`.
   - Update `get_exercise_speech_text()` to prefer explicit `speech_text` (if stored in metadata/field) or strip instruction prefixes as today.

5. **Verify Phase 1**
   - Run migrations, run `python manage.py seed_english_app`, run `python manage.py test projects.english_app`.

---

## Phase 2 — Massive Curriculum Expansion (Content First)

Goal: Turn a 15-minute demo into a genuinely rich English practice course.

Target curriculum size (built incrementally per level):

| Level | Modules | Lessons / Module | Total Lessons | Exercises / Lesson | Total Exercises |
|---|---:|---:|---:|---:|---:|
| Beginner | 6 | 4 | 24 | 7–8 | ~180 |
| Medium | 6 | 4 | 24 | 7–8 | ~180 |
| Expert | 6 | 4 | 24 | 8 | ~192 |
| **Total** | **18** | **4** | **72** | **7–8** | **~550** |

1. **Beginner (`seed_data/beginner.json`)** — 6 modules × 4 lessons:
   1. Greetings, Introductions & Polite Expressions
   2. Numbers, Time, Dates & Everyday Questions
   3. Daily Routines & Simple Present
   4. Food, Shopping & Directions
   5. Family, Home & Describing People
   6. Present Continuous & Simple Past Basics

2. **Medium (`seed_data/medium.json`)** — 6 modules × 4 lessons:
   1. Past vs Present Perfect & Storytelling
   2. Future Plans, Promises & Predictions
   3. Workplace Meetings, Updates & Small Talk
   4. Travel, Hotels, Airports & Emergencies
   5. Opinions, Agreeing & Disagreeing Politely
   6. Emails, Requests & Practical Problem Solving

3. **Expert (`seed_data/expert.json`)** — 6 modules × 4 lessons:
   1. High-Impact Phrasal Verbs & Collocations
   2. Idioms & Natural Spoken Expressions
   3. Conditionals, Modals & Subjunctive Nuance
   4. Persuasive Writing & Structuring Arguments
   5. Diplomacy, Hedging & Handling Pushback
   6. Executive Presentations, Interviews & Negotiations

4. **Quality rules for every lesson**
   - Every module mixes **vocabulary, grammar, reading, listening, and practice** lessons (so `lesson_type='listening'` is actually used!).
   - Every **reading** lesson includes a real `passage` (60–180 words depending on level) and comprehension questions grounded in it.
   - Every **listening** lesson includes a `dialogue` or audio script with multiple unique listening exercises.
   - Every lesson includes **at least 1 unique listening exercise and 1 unique speaking exercise** matched to that lesson's topic — zero recycled *"Good communication builds confidence."*
   - Mix button-tap `mcq` with true typed `fill_blank` (`options: []`) plus `accepted_answers`.
   - Include a concise `vocabulary` list inside `content` to feed future Flashcards automatically.

5. **Verify Phase 2**
   - Add automated seed-integrity tests in `tests.py` (no duplicate codes, all `mcq` options contain answer, all listening/speaking items have non-empty unique-per-lesson prompts, reading lessons contain non-empty `passage`).
   - Run `seed_english_app` twice to confirm idempotency and run the test suite.

---

## Phase 3 — Modular Lesson Player & New Exercise Types

Goal: Make practicing inside each lesson feel engaging, modern, and effective.

1. **Refactor `native-eng-app/src/app/lesson/[id].tsx`**
   - Split the 729-line screen into focused components under `src/components/lesson/`:
     - `StudyCard.tsx` (renders `explanation`, `passage`, `dialogue` with per-speaker TTS, `vocabulary` list, and `examples` with `1.0x` / `0.75x` audio).
     - `McqExercise.tsx`
     - `FillBlankExercise.tsx` (supports both option-tap and typed input with optional hint button).
     - `AudioExercise.tsx` (listening dictation + speaking mic/fallback).
     - `LessonResult.tsx` (score, XP, unlock banner, per-question review).
   - Keep `lesson/[id].tsx` as a clean state orchestrator.

2. **Add a wrong-answer retry queue**
   - Track first-attempt answers for final score/accuracy reporting.
   - When a learner misses an exercise, append it to the end of the lesson queue so they must retry and get it right before finishing the lesson (Duolingo-style).
   - Still submit the real first-attempt answers (or tracked attempts) to `POST /lessons/{id}/submit`.

3. **Add 2 new interactive exercise types (Backend + Frontend)**
   - **`word_order` (Sentence Builder)**
     - Backend: add `'word_order'` to `QUESTION_TYPE_CHOICES`; store word chips in `options` (shuffled) and target sentence in `correct_answer` (plus `accepted_answers`). Grade by normalized token sequence.
     - Frontend: `WordOrderExercise.tsx` — tap chips to assemble/remove words in order.
   - **`matching` (Pair Matching)**
     - Backend: add `'matching'` to `QUESTION_TYPE_CHOICES`; store pairs in `metadata`/`options` (e.g., `[{ left, right }]`) and canonical JSON/string answer key. Grade exact pair mapping.
     - Frontend: `MatchingExercise.tsx` — two columns of tappable cards with matched/error feedback.

4. **Update `native-eng-app/src/api/types.ts`**
   - Add `passage`, `dialogue`, `vocabulary` to `LessonDetail['content']`.
   - Add `'word_order' | 'matching'` to `Exercise['question_type']` and any `metadata` field.

5. **Verify Phase 3**
   - Add backend grading tests for `word_order`, `matching`, and `accepted_answers`.
   - Run `npx expo lint` and `npx tsc --noEmit`.

---

## Phase 4 — Daily Retention, Mistakes Review & Practice Hub

Goal: Give learners a reason to open the app every day even after completing lessons.

1. **Daily Streak & Activity (`backend`)**
   - Add `UserDailyActivity` model (`user`, `date`, `xp_earned`, `lessons_completed`, `exercises_completed`, unique on `(user, date)`).
   - Add `daily_xp_goal`, `current_streak`, `longest_streak`, `last_active_date` on `User` (or compute from `UserDailyActivity`).
   - Update `submit_lesson_answers()` and `submit_speaking_answer()` to record daily activity and update streaks atomically.
   - Expose streak stats in `GET /auth/me` and `GET /progress`.

2. **Mistakes Tracking & Review Queue (`backend`)**
   - Add `UserMistake` model (`user`, `exercise`, `last_wrong_answer`, `wrong_count`, `mastered`, `updated_at`, unique on `(user, exercise)`).
   - Upsert on wrong answers during `submit_lesson_answers()` (and optionally `check_exercise_answer()`); mark `mastered=True` when answered correctly in review.
   - Endpoints:
     - `GET /practice/mistakes` — list unmastered mistakes (optionally limit to 5–10).
     - `POST /practice/mistakes/{exercise_id}/review` — check answer, update mastery, award small review XP.

3. **Vocabulary Bank & Quick Drills (`backend`)**
   - Add `GET /practice/vocabulary` — aggregates `content.vocabulary` items from the learner's completed/unlocked lessons.
   - Add `GET /practice/quick-drill?type=mixed|listening|speaking` — returns 5–8 randomized exercises drawn from unlocked lessons so users can practice endlessly without waiting to unlock new modules.
   - Add `POST /practice/quick-drill/submit` — grades the drill, records daily XP/streak, and logs any new mistakes.

4. **Frontend Practice Hub (`native-eng-app`)**
   - Add a new **Practice** tab (`src/app/(tabs)/practice.tsx`) between Learn and Progress, or a prominent section on Home with cards for:
     - **Daily Streak & Goal Ring** (also shown in the Home header).
     - **Review Mistakes** (badge showing count of unmastered mistakes).
     - **Vocabulary Flashcards** (flip card + TTS audio + "Got it / Practice again").
     - **Quick Drill** (Mixed, Listening, Speaking 5-question sessions).
     - **Voice Practice** (link to upgraded screen below).

5. **Verify Phase 4**
   - Backend tests for streak increment, streak reset after missed day, mistake creation/mastery, vocabulary aggregation, and quick-drill submission.
   - Frontend `npx expo lint` and `npx tsc --noEmit`.

---

## Phase 5 — Upgrade Voice Practice

Goal: Turn Voice Practice from a static echo box into a real roleplay tutor.

1. **Curated Scenarios (`backend`)**
   - Create a `VoiceScenario` model (or JSON-backed catalog endpoint `GET /voice/scenarios`) with:
     - `slug`, `title`, `level`, `description`, `ai_role`, `user_role`, `starter_message`, `goals` (3 checklist goals per roleplay), `useful_phrases`.
   - Seed 3–4 scenarios per level (e.g., *Beginner*: Ordering at a Café, Introducing Yourself, Asking Directions; *Medium*: Job Interview Intro, Hotel Check-In, Daily Team Standup; *Expert*: Pitching a Proposal, Negotiating Deadlines, Resolving a Client Escalation).

2. **Smarter `create_voice_chat_reply` (`services.py`)**
   - Add an optional LLM adapter interface controlled by environment settings (e.g. API key/provider in settings).
   - Return structured feedback: `reply_text`, `grammar_tip`, `corrected_sentence`, `better_phrasing`, and `goals_hit`.
   - Keep a deterministic **scenario-aware** rule-based fallback when no API key is configured (varying replies by turn count, checking for keywords/length/question marks instead of returning the exact same string every turn).

3. **Frontend `src/app/voice-practice.tsx`**
   - Replace the freeform scenario `TextInput` with a scenario picker filtered by unlocked level.
   - Show the AI's starter message immediately, display useful phrase chips learners can tap/hear, and render inline grammar correction cards under each reply.
   - Allow tapping the speaker icon on any assistant turn to replay audio (`1.0x` / `0.75x`).

---

## Phase 6 — Auth Hardening, Placement Test & Polish

Goal: Prepare the app for real learners.

1. **Placement / "Test Out" Quiz**
   - Allow new or returning learners to take a short 10-question diagnostic to unlock Medium (or Expert) without grinding through Beginner basics, keeping the sequential path as the default.
2. **Real Authentication Verification**
   - Add OTP or PIN/password support on `register` / `login` before production deployment (mobile-only login currently lets anyone sign in with a known 10-digit number).
3. **Minor Frontend Cleanup**
   - Remove the `setTimeout(..., 0)` workaround in `src/app/(tabs)/index.tsx` when syncing `selected` with `user.current_level`.
   - Add offline/empty-state polish and consistent pull-to-refresh on Practice/Module screens.
   - Keep `LessonScreen` and `Practice` components strictly typed with zero lint warnings.

---

## Verification Checklist (Run After Each Phase)

- **Backend** (from `E:\django-common-backend\backend`):
  - `python manage.py makemigrations --check --dry-run`
  - `python manage.py migrate`
  - `python manage.py seed_english_app` (run twice to verify idempotency)
  - `python manage.py test projects.english_app`
- **Frontend** (from `E:\django-common-backend\native-eng-app`):
  - `npx expo lint`
  - `npx tsc --noEmit`
  - Manual smoke check on Beginner → Medium → Expert flow, listening/speaking playback, and error/retry states.

---

## Recommended Execution Order

1. Start with **Phase 1** (bug fix + `code` + `accepted_answers` + JSON seed loader).
2. Immediately execute **Phase 2** (expand to 18 modules / 72 lessons / ~550 exercises in JSON).
3. Do **Phase 3** (split `lesson/[id].tsx`, retry queue, `word_order` & `matching`).
4. Do **Phase 4** (streaks, mistakes review, flashcards, quick drills).
5. Finish with **Phase 5** (curated voice scenarios + smarter coach) and **Phase 6** (placement test + auth hardening + polish).
