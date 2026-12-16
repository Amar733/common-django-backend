# English Learning App — React Native (Expo) Implementation Plan

Step-by-step blueprint for the React Native mobile frontend in **`E:\django-common-backend\native-eng-app`**, connected to the Django + Django Ninja backend at `/api/english-app/`.

## Implementation Status

- [x] Step 1: Create the React Native Project (`E:\django-common-backend\native-eng-app`)
- [x] Step 2: Backend Connection & Environment Setup
- [x] Step 3: Folder Structure (`src/app/`, `src/api/`, `src/components/`, `src/context/`)
- [x] Step 4: Typed API Client (`src/api/types.ts`, `client.ts`, `englishApp.ts`)
- [x] Step 5: Authentication & Session Flow (`src/context/AuthContext.tsx`)
- [x] Step 6: Core Learning Screens (Auth, Learn, Module, Lesson, Progress, Profile)
- [x] Step 7: Fix XP & Level State Sync (`refreshUser()` after quiz submit + level tab sync)
- [x] Step 8: Verification & Testing Checklist (`npx tsc --noEmit`, `npx expo lint`, end-to-end flows)
- [x] Step 9: Voice Interaction Plan (Phase 1 on-device `expo-speech` + `expo-speech-recognition`; Phase 2 backend audio & AI roleplay)

---

## Tech Stack & Choices

- **Framework:** React Native (`0.88.x`) with **Expo SDK 58** + **TypeScript** + **Expo Router** (`src/app/` file-based navigation)
- **State & Persistence:**
  - `expo-secure-store` (with `localStorage` fallback on web) for persisting the Bearer `token`
  - **Voice (remaining to add):** `expo-speech` (on-device Text-to-Speech), `expo-speech-recognition` (on-device Speech-to-Text via Expo Dev Build), and `expo-audio` (recorded audio in Phase 2)
  - React Context (`src/context/AuthContext.tsx`) for `user`, `token`, `signIn`, `signUp`, `signOut`, `refreshUser`, and `updateLevel`
  - `@tanstack/react-query` for caching levels, modules, lessons, and progress
- **UI & Icons:** `@expo/vector-icons` (`Ionicons`) + clean StyleSheet design tokens (`src/theme/colors.ts`)

---

## [x] Step 1: Create the React Native Project (`E:\django-common-backend\native-eng-app`)

Already initialized with Expo SDK 58, `expo-router`, `expo-secure-store`, `@tanstack/react-query`, and `@expo/vector-icons`.

When adding voice in Step 9, install the audio/speech packages with:

```bash
cd E:\django-common-backend\native-eng-app
npx expo install expo-speech expo-audio
```

---

## [x] Step 2: Backend Connection & Environment Setup

Configured in `E:\django-common-backend\native-eng-app\.env`:

```env
EXPO_PUBLIC_API_URL=http://<YOUR_PC_LAN_IP>:8000/api/english-app
```

### Important Local Dev URL Rules
- **Expo Web / iOS Simulator:** `http://localhost:8000/api/english-app`
- **Android Emulator:** `http://10.0.2.2:8000/api/english-app`
- **Physical Phone on Wi-Fi:** `http://<YOUR_PC_LAN_IP>:8000/api/english-app`
  - Replace `localhost` in the app's `.env` with the PC's current Wi-Fi IPv4 address (for this setup, `192.168.1.5`).
  - Start Django in PowerShell from `E:\django-common-backend\backend` (replace the IP if it changes):
    ```powershell
    $env:ALLOWED_HOSTS = "localhost,127.0.0.1,10.0.2.2,192.168.1.5"
    python manage.py runserver 0.0.0.0:8000
    ```
  - Allow Python through Windows Firewall on private networks, and keep the phone and PC on the same Wi-Fi.
  - Ensure `http://localhost:8081` is in `CORS_ALLOWED_ORIGINS` (already configured by default in `config/settings.py`)

---

## [x] Step 3: Folder Structure (`E:\django-common-backend\native-eng-app`)

```text
native-eng-app/
├── .env
├── app.json
├── package.json
└── src/
    ├── api/
    │   ├── client.ts                # Fetch wrapper handling { success, message, data } + Bearer token
    │   ├── types.ts                 # TypeScript interfaces matching backend responses
    │   └── englishApp.ts            # Typed API functions for all 11 backend endpoints
    ├── app/                         # Expo Router screens
    │   ├── _layout.tsx              # Root layout: QueryClientProvider, AuthProvider, AppGate
    │   ├── (auth)/
    │   │   ├── _layout.tsx
    │   │   ├── login.tsx            # Mobile number login
    │   │   └── register.tsx         # Name, mobile, starting level picker (Beginner/Medium/Expert)
    │   ├── (tabs)/
    │   │   ├── _layout.tsx          # Bottom tabs: Learn, Progress, Profile
    │   │   ├── index.tsx            # Learn Home: Level switcher + Modules for selected level
    │   │   ├── progress.tsx         # XP, completed lessons, Beginner/Medium/Expert progress bars
    │   │   └── profile.tsx          # User info, change current_level, logout
    │   ├── module/
    │   │   └── [id].tsx             # Module details + ordered lessons (with completion & best_score)
    │   └── lesson/
    │       └── [id].tsx             # Lesson explanation/examples + interactive quiz + results review
    ├── components/
    │   ├── LevelTabs.tsx            # Beginner / Medium / Expert segmented selector
    │   ├── ModuleCard.tsx           # Module card with lesson count + completion bar
    │   └── LessonRow.tsx            # Lesson item showing type badge, XP reward, check/score
    ├── context/
    │   └── AuthContext.tsx          # Token storage, auto-login via /auth/me, login/register/logout
    └── theme/
        └── colors.ts                # Color palette, level badge colors, spacing
```

---

## [x] Step 4: Typed API Client (`src/api/types.ts`, `client.ts`, `englishApp.ts`)

Match the exact Django Ninja backend contracts:

### Response Envelope
Every endpoint returns:
```ts
export interface ApiResponse<T> {
  success: boolean;
  message: string;
  data: T;
}
```
In `client.ts`:
- Read `EXPO_PUBLIC_API_URL` (with `Platform.OS === 'android'` dev fallback helper if needed).
- Attach `Authorization: Bearer <token>` when a token is stored.
- Parse JSON; if `!response.ok || !json.success`, throw an `ApiError(response.status, json.message)`.
- On `401`, trigger automatic sign-out in `AuthContext` so rotated/invalid tokens return the user to Login cleanly.

### Exact Backend Endpoints to Wrap in `src/api/englishApp.ts`
1. `register(payload: { first_name: string; last_name: string; mobile: string; current_level: Level })`
   - `POST /auth/register` → `{ token, user }`
2. `login(mobile: string)`
   - `POST /auth/login` → `{ token, user }`
3. `getMe()`
   - `GET /auth/me` → `User` (`id, first_name, last_name, mobile, current_level, xp, created_at`)
4. `updateLevel(current_level: Level)`
   - `PATCH /auth/level` → updated `User`
5. `logout()`
   - `POST /auth/logout` → rotates server token
6. `getLevels()`
   - `GET /levels` → `LevelSummary[]` (`level, label, description, module_count, lesson_count`)
7. `getModules(level?: Level)`
   - `GET /modules?level=...` → `ModuleSummary[]` (`id, level, title, slug, description, order, lesson_count`)
8. `getModuleDetail(moduleId: number)`
   - `GET /modules/{moduleId}` (with Bearer token when logged in so each lesson includes `is_completed` and `best_score`)
9. `getLessonDetail(lessonId: number)`
   - `GET /lessons/{lessonId}` → lesson `content` (`explanation`, `examples`) + `exercises` (without `correct_answer`)
10. `submitLesson(lessonId: number, answers: { exercise_id: number; answer: string }[])`
    - `POST /lessons/{lessonId}/submit` → `{ lesson_id, score, passed, xp_awarded, total_xp, is_completed, results }`
11. `getProgress()`
    - `GET /progress` → `{ xp, current_level, total_completed_lessons, levels, modules }`

---

## [x] Step 5: Authentication & Session Flow (`src/context/AuthContext.tsx`)

1. On app startup (`src/app/_layout.tsx`):
   - Load `token` from `expo-secure-store` (or `localStorage` on web).
   - If a token exists, call `GET /auth/me` to validate it and populate `user`.
   - If `401`, clear stored token and route to `/(auth)/login`.
2. **Register Screen (`src/app/(auth)/register.tsx`):**
   - Inputs: `first_name`, `last_name`, 10-digit `mobile`, and a 3-card level picker (`Beginner`, `Medium`, `Expert`).
   - Validates non-empty names and 10 numeric digits client-side before calling `POST /auth/register`.
   - Saves returned `token`, sets `user`, and redirects to `/(tabs)`.
3. **Login Screen (`src/app/(auth)/login.tsx`):**
   - Input: 10-digit `mobile`.
   - Calls `POST /auth/login`, stores `token`, and redirects to `/(tabs)`.
4. **Logout (`src/app/(tabs)/profile.tsx`):**
   - Calls `POST /auth/logout` (rotates token on backend), clears local token & React Query cache, and redirects to `/(auth)/login`.

---

## [x] Step 6: Core Learning Screens

### 1. Learn Home (`src/app/(tabs)/index.tsx`)
- **Top Header:** Greeting (`Hi, {first_name}`), total **XP badge**, and active level pill.
- **Level Switcher (`LevelTabs`):**
  - Displays `Beginner`, `Medium`, and `Expert` fetched from `GET /levels` (showing `module_count` and `lesson_count` per tier, defaulting to `user.current_level`).
  - Allows browsing modules across any level or switching focus cleanly.
- **Module List:**
  - Fetches `GET /modules?level={selectedLevel}` and merges completion info from `GET /progress`.
  - Each `ModuleCard` shows title, description, lesson count, and completion progress bar.
  - Tapping a card navigates to `/module/{id}`.

### 2. Module Detail (`src/app/module/[id].tsx`)
- Fetches `GET /modules/{id}` (authenticated, so each lesson includes `is_completed` and `best_score`).
- Shows module header (level badge, title, description) and ordered `LessonRow` list:
  - Lesson type tag (`vocabulary`, `grammar`, `reading`, `listening`, `practice`)
  - `+{xp_reward} XP` badge
  - Status icon: green checkmark + `Best: {best_score}%` if completed, or "Start" / "Retry"
- Tapping a lesson navigates to `/lesson/{id}`.

### 3. Lesson & Interactive Quiz (`src/app/lesson/[id].tsx`)
- Fetches `GET /lessons/{id}`.
- **Part A — Study Section:**
  - Displays lesson `summary`, `content.explanation`, and bulleted `content.examples`.
  - If `exercises.length === 0` (theory/reading lesson): show a **"Mark as Completed"** button that calls `POST /lessons/{id}/submit` with `{ answers: [] }`.
- **Part B — Practice Quiz:**
  - Render exercises one at a time (with step indicator `1 / 3`) or as a scrollable list.
  - For `mcq` and `fill_blank` with `options.length > 0`: render tappable option chips/cards.
  - For `fill_blank` with empty `options`: render a `TextInput` for typed answers.
  - **Submit Button:** Disabled until all exercises have an answer; posts `{ answers }` to `POST /lessons/{id}/submit`.
- **Part C — Feedback & Results View:**
  - Show `score%`, pass/fail state (`passed` when `score >= 60`), and `+xp_awarded XP` celebration banner (noting `0 XP` on retries when already completed).
  - Show per-question review cards (`is_correct`, `user_answer`, `correct_answer`, and `explanation`).
  - Actions: **"Try Again"** (if failed or wants 100%) or **"Back to Module"** (invalidating `module`, `progress`, and `me` queries so XP and checkmarks update immediately).

### 4. Progress Screen (`src/app/(tabs)/progress.tsx`)
- Fetches `GET /progress`.
- Displays summary stats: **Total XP**, **Total Completed Lessons**, and **Current Level**.
- Displays **Level Breakdown Cards** for `Beginner`, `Medium`, and `Expert` (`completed_lessons / lesson_count`, `completed_modules`, and `completion_percent` progress bar).
- Displays **Module Breakdown List** grouped or filterable by level.

### 5. Profile Screen (`src/app/(tabs)/profile.tsx`)
- Displays learner details (`first_name`, `last_name`, `mobile`, `xp`).
- **Target Level Selector:** Lets user switch `current_level` between `beginner`, `medium`, and `expert` via `PATCH /auth/level`.
- **Log Out** button calling `POST /auth/logout`.

---

## [ ] Step 7: Fix XP & Level State Sync (`src/app/lesson/[id].tsx`, `src/app/(tabs)/index.tsx`)

1. **Immediate XP update after `POST /lessons/{id}/submit`:**
   - `src/app/lesson/[id].tsx` currently invalidates `['me']`, but `user.xp` on Home and Profile comes from `AuthContext` state (`getMe()` on mount).
   - Call `await refreshUser()` from `useAuth()` inside `submit()` (or expose a `setUserXp` helper) alongside invalidating `['progress']` and `['module', lesson.module_id]`.
2. **Sync active level tab when `user.current_level` changes:**
   - In `src/app/(tabs)/index.tsx`, sync `selected` when `user?.current_level` is updated from Profile (or keep independent if browsing freely is preferred).

---

## [ ] Step 8: Verification & Testing Checklist

1. **Backend Running:**
   - In `E:\django-common-backend\backend`: run `python manage.py runserver 0.0.0.0:8000` (with seeded Beginner, Medium, and Expert data).
2. **Frontend Type Check & Lint:**
   - `npx tsc --noEmit`
   - `npx expo lint`
3. **End-to-End Manual Flows:**
   - Register a new learner with `Beginner` selected → verify Home defaults to Beginner modules.
   - Switch between `Beginner`, `Medium`, and `Expert` tabs → verify 2 seeded modules appear per level.
   - Open a lesson → read explanation & examples → submit wrong answers (`score < 60`) → verify `passed: false`, `0 XP`, and explanations shown.
   - Retry and submit correct answers → verify `passed: true`, `+10 XP` awarded, checkmark & `100%` shown on Module screen, and Progress tab updates.
   - Re-submit the completed lesson → verify XP does **not** double.
   - Change `current_level` in Profile → restart app → verify token & level persist.
   - Logout → verify old session clears and redirects to Login.

---

## [ ] Step 9: Voice Interaction Plan (Listening & Speaking)

Add voice in two phases so you can ship listening + basic speaking immediately, then upgrade to AI pronunciation/roleplay later.

### Phase 1: On-Device Voice (Zero Backend Cost, Works Today)

1. **Listening (Text-to-Speech with `expo-speech`)**
   - Create `src/utils/speech.ts` wrapping `Speech.speak(text, { language: 'en-US', rate })` and `Speech.stop()`.
   - Add a **Listen (`1.0x`)** and **Slow (`0.75x`)** speaker button on:
     - Every example sentence in `src/app/lesson/[id].tsx` (`content.examples`)
     - Every exercise prompt in `src/app/lesson/[id].tsx`
     - `listening` lessons (optionally auto-hide text or toggle transcript while listening).
2. **Speaking (Speech-to-Text with `expo-speech-recognition`)**
   - Install `expo-dev-client` with `npx expo install expo-dev-client`, then create or rebuild an **Expo Development Build** (`npx expo run:android` / `npx expo run:ios` or `eas build --profile development`). Native mic recognition does not run inside Expo Go.
   - Expo Go can still run the app with typed answers; microphone recognition is only enabled in a development build.
   - Start Metro for the development build with `npx expo start --dev-client`. Rebuild the development app after adding or changing native dependencies.
   - Request microphone + speech recognition permissions cleanly on tap.
   - Add a **Hold / Tap to Speak** mic button inside `src/app/lesson/[id].tsx`:
     - For `mcq` or `fill_blank`: transcribe the user's spoken answer and fill/match the answer before submitting to `POST /api/english-app/lessons/{id}/submit`.
     - For `speaking` exercises (once added on backend): display the target sentence, capture spoken transcript, and submit it.

### Phase 2: Server Audio Grading & AI Voice Roleplay (Medium / Expert)

1. **Recorded Audio Pronunciation Check**
   - Record learner speech with `expo-audio` (`.m4a`/`.wav`) and upload via `multipart/form-data` to `POST /api/english-app/exercises/{id}/speak`.
   - Display backend response: recognized `transcript`, `accuracy_score` (`0..100`), highlighted `missing_words` / `extra_words`, and `passed` status.
2. **AI Voice Conversation / Roleplay Screen (`src/app/voice-practice.tsx`)**
   - Add a **"Practice Speaking"** card on the Learn Home tab with scenarios by level (e.g., *Introducing Yourself* for Beginner, *Ordering & Travel* for Medium, *Job Interview / Executive Pitch* for Expert).
   - Turn-based loop:
     1. Record learner voice with `expo-audio` → upload to `POST /api/english-app/voice/chat` (with `scenario` and conversation history).
     2. Backend transcribes, generates a level-appropriate reply + gentle grammar tip, and returns `{ user_transcript, reply_text, grammar_tip, audio_url? }`.
     3. Play `audio_url` via `expo-audio` or speak `reply_text` via `expo-speech`.
3. **Security Rule:** Keep all AI / Speech-to-Text API keys strictly on the Django backend (`.env`) — never embed API keys in the React Native bundle.
