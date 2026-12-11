# PrepMate AI – MongoDB Database (Phase 4 implemented)

## What MongoDB, Atlas, PyMongo and a connection string are

- **MongoDB** is a database that stores documents (JSON-like records with
  fields) grouped into collections. Unlike SQL tables, documents in one
  collection do not need identical fields — handy for learning plans,
  messages and feedback that grow over time.
- **MongoDB Atlas** is MongoDB hosted by MongoDB Inc. in the cloud
  (free tier is enough for this project). You do not install a server;
  you create a cluster on their website and connect over the internet.
- **PyMongo** is MongoDB's official Python library. It sends Python
  dicts to MongoDB and returns dicts back. This project uses PyMongo
  only — no PostgreSQL, MySQL, SQLAlchemy, or Motor (async driver).
- A **connection string** (`MONGODB_URI`) is one long secret address like
  `mongodb+srv://<username>:<password>@<cluster>.mongodb.net/...`.
  It contains your username and password, so it is treated like a key:
  backend `.env` file only, never GitHub, never frontend code.

## How to create a free Atlas database (step by step)

1. Go to <https://cloud.mongodb.com> and create a free account / project.
2. Create a cluster: choose the free **M0** tier, any cloud/provider/region.
3. Create **Database User**: username + strong password (save them safely).
4. **Network Access → Add IP Address**: for development you may add
   `0.0.0.0/0` (allow from anywhere) — convenient at home/hackathon,
   but understand anyone who learns your password could connect.
   Tighten this (your own IP only) before any real deployment.
5. **Connect → Drivers → Python**: Atlas shows a connection string like
   `mongodb+srv://<username>:<password>@<cluster>...`.
   Replace `<username>`/`<password>` with your database user, and append
   `?retryWrites=true&w=majority` if missing.
6. Put it in the **backend** environment only:
   - Copy root `.env.example` to `backend/.env` (git-ignored), or
   - in PowerShell: `$env:MONGODB_URI = "mongodb+srv://..."`.
   Optionally set `MONGODB_DB_NAME=prepmate_db` (default if unset).
7. Start the backend (commands below). On startup the app pings MongoDB,
   creates the 10 collections below if missing, and creates indexes.
   No sample records are inserted and nothing is ever deleted.
8. Verify: open `http://127.0.0.1:8000/api/health` — expect
   `"database": "connected"` and `"status": "healthy"`.

## How FastAPI connects (Phase 4 code map)

| File | Job |
|---|---|
| `backend/app/core/config.py` | Reads `MONGODB_URI` / `MONGODB_DB_NAME` from env or `backend/.env` (then root `.env`). Placeholder from `.env.example` counts as "not configured". |
| `backend/app/db/mongodb.py` | `MongoDB` manager: creates PyMongo client (injectable for tests), `ping`, `ensure_database_structure`, `close`. Importing it connects to nothing. |
| `backend/app/main.py` | Lifespan: connects at startup when configured, logs a clear warning (never the URI) and continues degraded when not; closes client at shutdown. |
| `backend/app/api/routes/health.py` | `GET /api/health` reports real status: healthy+connected, or degraded+not_configured/unavailable. Never exposes secrets. |

Tests: `backend/tests/test_database.py` uses fake clients (no network,
no real data). `backend/tests/test_mongodb_atlas.py` is an optional,
read-only real-cluster test, skipped unless `RUN_ATLAS_TESTS=1`.

Database: **MongoDB Atlas**, database name `prepmate_db`, via PyMongo.
Every document has `user_id`. Session-scoped docs also have `session_id`.
No document is ever read without a `user_id` filter (data isolation).

## Collections

### 1. users
Login identity for one student (implemented in the final corrections
round). One document per account; unique indexes on `user_id` and on
`email` (lowercased) prevent duplicate accounts. Plain-text passwords
are never stored:
`{_id, user_id (uuid hex), name, email, password_hash (bcrypt),
last_login_at, created_at, updated_at}`
Auth endpoints are `POST /api/auth/register`, `POST /api/auth/login`,
`GET /api/auth/me` (see docs/API.md). All other user-specific APIs take
the effective `user_id` from the verified JWT — existing documents are
unchanged and keep their original `user_id`.

> Legacy development data: records created before auth exist under the
> old demo id `dev-user-001` (profiles/plans/sessions/etc.). They are
> deliberately NOT deleted, overwritten, or silently reassigned. A newly
> registered account starts with its own empty data; the old demo
> records remain untouched in MongoDB under `dev-user-001` and are only
> reachable by a token whose user is that id (no such account is created
> by the app — there is no hardcoded/default login).

### 2. student_profiles
Onboarding answers (implemented in Phase 5, one document per `user_id`,
enforced by the unique `idx_user_id` index):
`{_id, user_id, name, college_name, degree_and_department,
current_semester, expected_graduation_year, cgpa, target_role,
programming_languages[], current_skills[], difficult_topics[],
preparation_goals[], explanation_style, learning_method,
study_time_minutes, created_at, updated_at}`
Learning-preference fields live inside this profile document in Phase 5;
later phases may also mirror them into `learning_preferences`.

### 3. learning_preferences
Feedback-derived teaching preferences (implemented in Phase 11). One
document per `user_id` (unique index), upserted by deterministic rules in
`memory_service` — a boolean is true only with ≥2 supporting signals and
more support than opposition:
`{_id, user_id, prefers_simple_explanations, prefers_shorter_explanations,
prefers_step_by_step, needs_more_practical_examples, wants_more_practice,
difficult_topics_from_feedback[], evidence{dimension:{support, oppose,
feedback_ids[]}}, practice_difficulty_observations{too_easy, just_right,
too_hard}, feedback_count, created_at, updated_at}`

### 4. learning_plans
AI provider-generated plan + user approval state (implemented in Phase 8).
One document per generation; GET returns the latest by `created_at`.
`target_role` and `daily_study_minutes` are copied from the student
profile (authoritative), never taken from AI text.
`{_id, user_id, plan_id, title, target_role, overall_goal,
duration_weeks, daily_study_minutes,
phases[{phase_number, name, weeks, objective, topics[],
daily_tasks[], practice_activities[], milestone}],
milestones[], status: "draft"|"approved",
progress_status: "not_started"|"in_progress"|"completed"|"paused",
created_at, updated_at}`

### 5. learning_sessions
One row per study session. Session number makes Session 1 vs 5 possible.
`{_id, user_id, session_id, session_number, started_at, ended_at,
last_activity_at, goal_text, topics_covered[], preferences_snapshot{}, summary}`

> Written by Phase 9 assistant chat: created on the session's first
> successful turn, `last_activity_at`/`topics_covered`/
> `preferences_snapshot.explanation_style` updated on later turns.

> `preferences_snapshot` freezes the preferences *used in that session*,
> so comparison shows real change over time – never rewritten history.
> Phase 12 additionally freezes `preferences_snapshot.adaptive_guidance`
> (teaching-guidance lines actually applied, max 5). Phase 13 reads this
> collection read-only (no new writes/collection): session history and
> the Session 1 vs Session 5 comparison join it with `messages`,
> session-linked `feedback`, and `assessment_results` by
> `(user_id, session_id)`. Per-session recommended difficulty is not
> stored, so Phase 13 recomputes it with the Phase 12 rules from attempts
> timestamped up to the session's `last_activity_at` (labelled
> `recomputed_from_attempts_up_to_session_end`; null with <3 attempts).

### 6. messages
Chat messages in a session (user + assistant).
`{_id, user_id, session_id, role: "user"|"assistant", content, created_at}`

> Written by Phase 9 assistant chat only after a successful AI provider reply
> (or a clarification follow-up). The last 6 messages of the same
> `(user_id, session_id)` are loaded as context for the next turn.

### 7. practice_questions
Generated questions (Phase 10). Answers/explanations are stored ONLY in
this backend collection and are never returned before submission.
`{_id, user_id, session_id|null, question_id, topic, difficulty,
question_type: "mcq"|"short_answer", question, options[],
correct_answer, explanation, marks, created_at}`

### 8. assessment_results
Verified evaluation of a submitted answer (Phase 10; marks computed by
the backend — MCQ exact match, short answer from validated AI
`score_percent`, correct at >=60%).
`{_id, user_id, session_id, question_id, topic, difficulty, question_type,
user_answer, is_correct, marks_awarded, max_marks, feedback,
key_concepts_covered[], missing_points[], correct_answer, explanation,
evaluated_at}`

> One document **per submission (attempt)**. There is deliberately no
> unique index on `question_id` and no deduplication: answering the same
> question again (e.g. retry after reading the explanation) creates a new
> document, and history lists every attempt newest-first. A single request
> still saves exactly one document — never zero on success, never two.

### 9. feedback
Explicit student feedback after teaching/practice (Phase 11).
`{_id, user_id, feedback_id, session_id|null, category:
"explanation"|"practice_difficulty"|"practice_evaluation"|"overall_experience",
rating: 1-5, comment, likes_simple_examples (derived at save time from
comment keywords), topic, difficulty_note: "too_easy"|"just_right"|"too_hard"|null,
wants_more_practice: bool|null, created_at}`

### 10. long_term_memory
Distilled memory derived from feedback (Phase 11) – read by the assistant
as prompt context. One document per `user_id` (unique index), rebuilt in
place on every feedback submit/refresh; never copies full conversations.
`{_id, user_id, summary, confirmed_preferences[], difficult_topics[],
weak_areas[] (mirror of difficult_topics), preferences{...booleans},
observations[], feedback_count, last_feedback_at, created_at, updated_at}`.
`strengths`/`completed_topics` from the original plan are intentionally
**not** populated yet — Phase 12 derives strong/weak topics live from
`assessment_results` on every request instead of storing them here, so
they can never disagree with the attempts. No new collection was added
in Phase 12; `learning_sessions.preferences_snapshot` additionally
freezes up to 5 `adaptive_guidance` lines actually used in that session.

## Relationships

```text
users.user_id
  |-< student_profiles.user_id          (1 profile per user)
  |-< learning_preferences.user_id      (1 current preference per user)
  |-< learning_plans.user_id            (many plans over time)
  |-< learning_sessions.user_id         (many sessions, session_number 1..N)
  |     |-< messages.session_id
  |     |-< practice_questions.session_id -> assessment_results.question_id
  |     `-< feedback.session_id
  `-< long_term_memory.user_id           (1 memory doc, updated each session)
```

## How Adaptation Actually Works (no faking)

Phase 11 storage (unchanged in Phase 12):

```text
feedback submitted -> saved to `feedback`
-> memory_service derives signals -> `learning_preferences` (confirmed
   only at >=2 supporting signals and support > oppose)
-> template summary/observations -> `long_term_memory`
```

Phase 12 behaviour (implemented, deterministic — `adaptive_service.py`
recomputes from the real documents on every request; nothing extra is
stored and no AI provider call is made):

```text
GET /api/adaptive/{user_id}  (also used internally by assistant + practice)
  reads: learning_preferences + long_term_memory   (confirmed preferences)
         assessment_results  last 20 attempts, difficulty window = last 10
         feedback            per-topic difficulty reports (Phase 11 signal)
  writes: <nothing>

  <3 scored attempts        -> sufficient_data:false, no difficulty guess
  recent average <50%       -> recommend easy + revise weak topics
  recent average >=80%      -> recommend one level up from mode level
  recent average 50-79%     -> keep mode level
  topic: >=2 attempts or >=2 feedback reports -> action + reason + evidence

Assistant: guidance block added to the AI provider prompt; the lines actually
used are frozen in learning_sessions.preferences_snapshot.adaptive_guidance.
Practice: difficulty:"adaptive" generates at the recommended difficulty
(response explains why); an explicit easy/medium/hard always overrides.
```

Session 1 vs Session 5 comparison (Phase 13, implemented): `/history`
reads `learning_sessions` snapshots (including the Phase 12
`adaptive_guidance`) joined with session-linked feedback and linked
attempt scores, via `GET /api/sessions/{user_id}`,
`GET /api/sessions/{user_id}/{session_number}` and
`GET /api/sessions/{user_id}/compare?first=1&second=5`. All reads are
scoped by `user_id`; a missing session is named in the response instead
of being invented. No collection or document shape changed in Phase 13
(the Assistant page now also sends its current `session_id` with
feedback, which the Phase 11 schema already supported).

Indexes (created in Phase 4 on startup, idempotent — safe every run):
`{user_id:1}` on every user-scoped collection (unique on `users`,
`student_profiles`, `learning_preferences`, `long_term_memory`, where one
document per user is the design), `{user_id:1, session_number:1}` on
learning_sessions, and `{session_id:1}` on messages, practice_questions,
assessment_results and feedback. An index stops MongoDB from scanning
every document on each query — like a book index speeds up finding a word.
MongoDB's default `_id` primary key is used; no custom `_id` scheme.

## Run and verify (Windows / PowerShell)

```powershell
cd D:\Vilnder\backend
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
# in another terminal:
Invoke-RestMethod http://127.0.0.1:8000/api/health
# expect (with valid Atlas settings in backend/.env):
# {"status":"healthy","app":"PrepMate AI API","version":"1.0.0","database":"connected"}
python -m pytest tests -v
# expect: mocked unit tests pass; optional Atlas test SKIPPED unless
# $env:RUN_ATLAS_TESTS = "1" is set with real credentials in backend/.env
```

## Security handling

- `MONGODB_URI` lives only in backend environment / git-ignored
  `backend/.env`. Root `.gitignore` ignores `.env` at any level —
  verify with `git check-ignore -v backend/.env` before committing.
- Never put the URI in frontend code, README examples, tests, or logs.
  App log/error messages and `/api/health` never include it.
- Use a dedicated database user (not your Atlas account password),
  a long random password, and restrict Network Access IPs beyond
  local development. Rotate the password if it is ever leaked.
- The backend must always filter queries by `user_id` (future phases),
  so one student can never read another student's records.

## Troubleshooting common errors

| Symptom in health/logs | Likely cause | Fix |
|---|---|---|
| `database: "not_configured"` | `MONGODB_URI` unset or still the `.env.example` placeholder | Put the real string in `backend/.env`, restart backend |
| `database: "unavailable"`, ping timeout | Atlas IP allowlist does not include you, or no network | Atlas → Network Access → add your current IP (or `0.0.0.0/0` for dev), wait ~1 min, retry |
| Authentication failed | Wrong username/password in URI | Atlas → Database Access: check/reset that user's password; URL-encode special characters (`@`, `:`, `/`) in the password |
| Invalid URI / client creation error | URI malformed (angle brackets `<...>` left in, spaces, missing `mongodb+srv://`) | Copy from Atlas Connect dialog, replace only username/password |
| Works on one Wi-Fi, not another | IP allowlist is per-network | Re-add the new public IP in Atlas Network Access |
| Tests fail only on Atlas test | `RUN_ATLAS_TESTS=1` without credentials/.env | Unset it for normal runs; mocked tests need no credentials |
