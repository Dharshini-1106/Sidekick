# PrepMate AI – API Reference

Base URL (from `frontend/src/services/api.js`):
`VITE_API_BASE_URL`, default `http://127.0.0.1:8000/api`.
Interactive docs while the backend runs: `http://127.0.0.1:8000/docs`.

## Phase 3–4

| Endpoint | Description |
|---|---|
| `GET /` | Backend running message |
| `GET /api/health` | App + MongoDB status (`healthy`/`degraded`, `connected`/`not_configured`/`unavailable`), plus `ai_configured` (key present only — NOT proof of live connectivity), `ai_model` (configured free-model id) and `auth_required` |
| `POST /api/auth/register` | Body `{"name","email","password"}` (password ≥8 chars, email validated + unique case-insensitively) → 201 `{access_token, token_type:"bearer", expires_in_minutes, user:{user_id,name,email}}`. Password stored bcrypt-hashed. Errors: 409 email already registered, 422 validation, 503 DB/auth not configured. |
| `POST /api/auth/login` | Body `{"email","password"}` → same token shape. Wrong password AND unknown email both return the identical generic 401 `Invalid email or password.` |
| `GET /api/auth/me` | Bearer token required → `{user_id, name, email}` of the token owner. 401 missing/invalid/expired token. |

**Protected APIs:** every user-specific endpoint below (profile, learning
plan, assistant, practice, feedback, memory, adaptive, sessions, plus
`/api/ai/generate` and `/api/agent`) requires `Authorization: Bearer <JWT>`.
The effective `user_id` comes from the verified token: supplying another
student's id in path/body returns 403, a missing/invalid/expired token
returns 401. Tokens expire after `ACCESS_TOKEN_EXPIRE_MINUTES`
(default 1440) and are signed with backend-only `AUTH_SECRET_KEY`.
`AUTH_REQUIRED=false` disables enforcement — used only by the automated
test suite (tests/conftest.py); never set it in a real deployment `.env`.
No endpoint returns passwords, hashes, or the signing secret.

## Phase 5 – Student profile (MongoDB `student_profiles`, one per `user_id`)

No authentication yet: the React demo uses development user id
`dev-user-001`. Anyone who knows a user_id could read/update that demo
profile — real login is a later phase.

### POST /api/profile  → 201 Created (409 if profile already exists)

```json
{
  "user_id": "dev-user-001",
  "name": "Sample Student",
  "college_name": "Sample College",
  "degree_and_department": "B.Tech – Computer Science",
  "current_semester": 6,
  "expected_graduation_year": 2027,
  "cgpa": 8.5,
  "target_role": "Java Developer",
  "programming_languages": ["Java", "SQL"],
  "current_skills": ["HTML", "Java loops"],
  "difficult_topics": ["DSA", "SQL JOINs"],
  "preparation_goals": ["Improve SQL"],
  "explanation_style": "simple",
  "learning_method": "examples",
  "study_time_minutes": 60
}
```

`user_id` is optional — the backend generates one when omitted.
`explanation_style` ∈ `simple|detailed|step-by-step`;
`learning_method` ∈ `examples|coding|theory`;
`cgpa` 0–10, `current_semester` 1–12, `expected_graduation_year` 2024–2035,
`study_time_minutes` 5–600. Invalid input → `422`.

Example response (201): the same fields plus `created_at` and `updated_at`
(UTC ISO timestamps). MongoDB `_id` is never returned.

### GET /api/profile/{user_id}  → 200 profile | 404 not found

### PUT /api/profile/{user_id}  → 200 updated profile | 404 not found

Partial update: send only the fields to change, e.g. `{"cgpa": 8.75}`.
`created_at` never changes; `updated_at` is refreshed.

### Errors (consistent JSON, no internal details leaked)

| Status | Meaning |
|---|---|
| 404 | No profile for that user_id |
| 409 | Profile already exists (use PUT to update) |
| 422 | Validation failed (field details from Pydantic) |
| 503 | Database unavailable (generic message only) |

## Phase 15 – OpenRouter connectivity test + status (backend only)

`POST /api/ai/generate` proves the backend can reach OpenRouter with the
configured key and a **free** model. It is a connectivity test, not the
learning assistant (teaching flows are LangGraph behind
`/api/assistant`, `/api/learning-plan`, `/api/practice`); the frontend
does not call it directly.

`GET /api/ai/status` (auth required, like `/generate`) returns
`{provider, configured, model, free_model, reachable}` without any
secret: `configured` only means a key is present; `reachable` is true
only when the provider's models endpoint answered 200 AND lists the
configured model. It performs no generation and costs no credits.
The active provider comes from `AI_PROVIDER` in `backend/.env`:
`openrouter` (default, free `:free` models) or `gemini` (Google Gemini
via `GEMINI_API_KEY`/`GEMINI_MODEL`). Note: `gemini-2.5-flash` and
`gemini-2.0-flash` now return 404 (“no longer available to new users”) —
the default Gemini model is `gemini-3.5-flash-lite`.

Request:

```json
{"prompt": "Say OK"}
```

Success (200):

```json
{"success": true, "response": "OK", "model": "google/gemma-4-31b-it:free"}
```

Errors (generic messages only — no key or provider details leaked):

| Status | Meaning |
|---|---|
| 422 | Prompt missing/blank/over 4000 characters |
| 503 | `OPENROUTER_API_KEY` not configured, or configured model is not a `:free` model |
| 502 | AI provider request failed (auth rejected, credits required, rate limited, timeout, provider error, or empty/malformed reply) — nothing is saved by generation flows on 502/503 |

Configuration (never commit a real key):

1. Create a free account at <https://openrouter.ai> and create an API key
   (Keys page). No billing/credits are required for `:free` models.
2. Add it **only** to the git-ignored `backend/.env`:
   `OPENROUTER_API_KEY=<your key>` and optionally
   `OPENROUTER_MODEL=google/gemma-4-31b-it:free` (must end in `:free`;
   see <https://openrouter.ai/models> for the current free list) and
   `OPENROUTER_TIMEOUT_SECONDS=60`.
3. Restart the backend. With no key set, generation returns 503 above
   and `GET /api/ai/status` reports `configured:false, reachable:false`.
   Paid models are never called and never used as a fallback.
4. Optional live test:
   `$env:RUN_OPENROUTER_TESTS="1"; python -m pytest tests/test_openrouter_live.py -v`
   (normal test runs mock the HTTP transport and need no key).

Implementation: `backend/app/services/openrouter_service.py` /
`backend/app/services/gemini_service.py` (the only places that call a
provider; selected by `get_ai_service()` in
`backend/app/services/ai_service.py` from `AI_PROVIDER`),
`backend/app/api/routes/ai.py`, schemas in `backend/app/schemas/ai.py`.
OpenRouter: OpenAI-compatible `POST https://openrouter.ai/api/v1/chat/completions`
over httpx with a Bearer header, `X-Title: PrepMate AI`, 60s timeout by
default. Gemini: official `google-genai` SDK, lazy client, 60s timeout
by default. Provider HTTP errors, timeouts and malformed/empty
responses are mapped to generic errors; keys and raw provider
bodies are never returned or logged.

## Phase 7 – LangGraph agent (first workflow)

`POST /api/agent/chat` runs one LangGraph turn (understand → clarity
check → follow-up question **or** AI provider response). Nothing is stored
and no memory/profile is read yet — see `docs/AGENT_WORKFLOW.md`.

Request: `{"user_id": "dev-user-001", "message": "Help me prepare for placement."}`

Unclear request (200, AI provider not called):

```json
{"detected_intent":"general_placement","student_goal":"","needs_clarification":true,
 "follow_up_question":"To help you well, could you tell me your placement goal or the topic you want to prepare? ...",
 "response":"<same follow-up question>","next_action":"ask_follow_up"}
```

Clear request, e.g. `"I want to prepare for a Java Developer role. Explain Java loops..."`:
200 with `needs_clarification:false`, AI provider-generated `response`,
`next_action:"responded"` — requires `OPENROUTER_API_KEY` in `backend/.env`;
without it: clean `503`. Blank/over-2000-char messages → `422`.
Provider failure → clean `502`. No keys or internal details are exposed.

## Phase 8 – Personalized learning plan

Built from the student's real MongoDB profile via AI provider (validated
JSON, saved to `learning_plans` as a draft). The student must provide
the preparation duration — it is never guessed.

| Endpoint | Description |
|---|---|
| `POST /api/learning-plan/generate` | Body `{"user_id":"...","duration_weeks":8}` → 201 saved draft plan. Errors: 404 no profile (complete onboarding), 400 follow-up question when duration missing, 503 AI provider not configured / DB down, 502 AI failure or invalid AI JSON, 422 validation. |
| `GET /api/learning-plan/{user_id}` | Latest saved plan → 200, or 404 when none exists yet. |
| `PUT /api/learning-plan/{user_id}` | `{"status":"approved"}` approve, `{"progress_status":"in_progress"}` progress, or `{"duration_weeks":4}` regenerate as a new draft. 404 when no plan exists. |

Generation runs as a small LangGraph subgraph
(`retrieve_profile → generate_and_save_plan`, in `app/agent/graph.py`)
around `app/services/learning_plan_service.py`; the Phase 7 chat
endpoint is unchanged. Plan response fields: `plan_id, user_id, title,
target_role, overall_goal, duration_weeks, daily_study_minutes,
phases[{phase_number,name,weeks,objective,topics,daily_tasks,
practice_activities,milestone}], milestones, status, progress_status,
created_at, updated_at`.

## Phase 9 – Learning assistant chat

One personalized tutor turn per request. The backend loads the student's
real profile + latest plan from MongoDB, detects intent/topic, answers via
AI provider in the student's preferred explanation style, validates the reply,
then saves the user + assistant messages (scoped by `user_id`/`session_id`).
Missing profile/plan is not an error — it continues with available data and
invents nothing. A genuinely unclear question gets a follow-up question
(no AI provider call) and that turn is saved too.

| Endpoint | Description |
|---|---|
| `POST /api/assistant/chat` | Body `{"user_id":"...","message":"...","session_id":"optional"}` → 200 `{"session_id","detected_intent","detected_topic","response","explanation_style_used","relevant_learning_plan_topic","next_suggested_action"}`. Omit `session_id` to start a new session (backend generates one and returns it). Errors: 503 AI provider not configured / DB down, 502 AI provider failure or empty/invalid reply (nothing saved), 422 validation (blank or >2000-char message). |

Recent context = last 6 messages of the **same** `user_id` + `session_id`
only. Practice generation, scoring, feedback and long-term memory are
Phases 10–12 — intentionally not in this endpoint.

## Phase 10 – Practice questions + evaluation

Generate placement questions (MCQ or short-answer) from the student's topic
choice, answer one at a time, and get verified feedback. Questions are
generated by AI provider, Pydantic-validated, and saved to `practice_questions`;
correct answers/explanations stay backend-only until submission. MCQ marking
is deterministic; short answers are judged by AI provider (structured output,
`score_percent` validated) and **marks are computed on the backend**
(`max_marks × score_percent/100`, correct at ≥60%). Every successful
submission saves one `assessment_results` document. Resubmitting the **same
question is a new attempt by design**: there is intentionally no idempotency
guard or deduplication (no idempotency key in the request, no unique index
on `question_id`), so each accepted submission adds a record and history
shows all attempts. (The React page separately blocks accidental second
submits within a session — after evaluation the submit button is replaced
by Next — but direct API retries are recorded as new attempts.) Nothing is
saved when AI provider/validation fails. Profile + latest plan are used as prompt context
when present (missing profile/plan still generates from the requested topic).

| Endpoint | Description |
|---|---|
| `POST /api/practice/generate` | Body `{"user_id":"...","session_id":"<optional real session id>|null","topic":"SQL","difficulty":"easy|medium|hard|adaptive","question_type":"mcq|short_answer","count":1-5}` → 201 `{user_id, topic, difficulty (difficulty actually used), difficulty_selection:"manual|adaptive", difficulty_reason, question_type, questions:[{question_id, topic, difficulty, question_type, question, options, marks}]}` — **no answers/explanations**. Optional `session_id` (student-chosen from their own sessions in the UI) is stored on the questions and copied to their assessments, so Session History can attribute those attempts to that session; omitted/null = unlinked (never inferred). `difficulty:"adaptive"` (Phase 12) resolves from the student's real history (see below); an explicit easy/medium/hard always wins. Errors: 503 AI provider not configured / DB down (incl. adaptive lookup failure — nothing generated), 502 AI provider failure or invalid/incomplete AI questions, 422 validation. |
| `POST /api/practice/submit` | Body `{"user_id":"...","question_id":"...","answer":"..."}` (MCQ answer = exact option text) → 201 `{…, submitted_answer, is_correct, marks_awarded, max_marks, feedback, correct_answer, explanation, key_concepts_covered[], missing_points[]}`. Errors: 404 question not found for this user, 422 answer not among MCQ options / validation, 503 AI provider not configured / DB down, 502 AI provider failure or invalid evaluation (nothing saved). |
| `GET /api/practice/{user_id}/history` | Newest-first attempts (max 50): `{user_id, total_attempts, results:[{question_id, topic, difficulty, question_type, submitted_answer, is_correct, marks_awarded, max_marks, feedback}]}`. Unknown user → 200 with empty list. |

Runs as two small LangGraph subgraphs (`app/agent/graph.py`:
`build_practice_generation_graph`, `build_practice_evaluation_graph`)
around `app/services/practice_service.py`; earlier graphs unchanged.
Feedback collection, persistent memory and adaptation are Phases 11–12.

## Phase 11 – Feedback collection + persistent learning memory

Students rate explanations/practice (1–5, optional comment/topic/session,
optional practice-difficulty note and more-practice flag). Everything is
**deterministic — no AI provider call**: keyword/structured signals are extracted
from the stored feedback, and a preference (simple/shorter/step-by-step/
more-examples/more-practice) becomes *confirmed* only with ≥2 supporting
signals and more support than opposition, so one ambiguous comment or one
low rating never creates a preference. Contradictory later feedback can
un-confirm it. Confirmed preferences, repeatedly-reported difficult topics
(≥2 signals), counts and source feedback IDs are upserted into
`learning_preferences` (one doc per user); a template summary +
observations are upserted into `long_term_memory` (one doc per user —
refreshing never duplicates). The assistant loads both as read-only prompt
context when present and continues normally when absent. Phase 11 only
makes the memory available; Phase 12 (below) turns it into changed
teaching/practice behaviour.

| Endpoint | Description |
|---|---|
| `POST /api/feedback` | Body `{"user_id":"...","category":"explanation|practice_difficulty|practice_evaluation|overall_experience","rating":1-5,"comment":"optional","topic":"optional","session_id":"optional","difficulty_note":"too_easy|just_right|too_hard|null","wants_more_practice":true|null}` → 201 `{feedback_id, user_id, session_id, category, rating, comment, topic, difficulty_note, wants_more_practice, created_at}` (no `_id`). Also recomputes preferences+memory. Errors: 422 validation (rating outside 1–5, missing fields), 503 DB down. |
| `GET /api/feedback/{user_id}?limit=20` | Recent feedback newest-first (limit 1–100): `{user_id, count, feedback:[…]}`. |
| `GET /api/memory/{user_id}` | `{user_id, has_memory, summary, confirmed_preferences[], difficult_topics[], observations[], feedback_count, last_feedback_at, updated_at}`. No memory yet → 200 with `has_memory:false` and empty fields. |
| `POST /api/memory/{user_id}/refresh` | Rebuilds preferences+memory by replaying stored feedback; returns the memory object (same shape as GET). Idempotent — still one doc per user. |

## Phase 12 – Adaptive learning behaviour

PrepMate visibly changes behaviour from the student's **real stored**
documents — `learning_preferences` + `long_term_memory` (Phase 11),
`assessment_results` (Phase 10) and `feedback` (Phase 11). Everything is
**deterministic — no AI provider call, no new collection, nothing stored
extra**: recommendations are recomputed from those documents on every
request (`app/services/adaptive_service.py`), so they can never drift
from the underlying evidence. A single low score or comment changes
nothing on its own.

Difficulty rules (attempt score % = `marks_awarded / max_marks × 100`,
marks computed by the backend in Phase 10):

- Loads the last **20** scored attempts; difficulty uses the last **10**.
- Fewer than **3** scored attempts → `sufficient_data:false`,
  `recommended_difficulty:null`, `score_trend:"insufficient"` and an
  honest reason ("needs at least 3…"). Practice `difficulty:"adaptive"`
  then falls back to **medium** with that reason in `difficulty_reason`.
- Average **<50%** → recommend **easy** ("rebuild basics first").
- Average **≥80%** → step **one level up** from the level mostly
  attempted (mode level; already hard stays hard).
- Average **50–79%** → keep the mode level.
- Trend compares first vs second half of the window (±10% →
  `improving`/`declining`, otherwise `steady`) and is appended to the reason.

Topic recommendations (each with `action`, `reason`, `priority` and an
`evidence` block — attempts, average %, incorrect attempts, feedback
reports, source):

- From attempts: needs **≥2 attempts** on the topic; average <50% →
  revise-basics action (**high** priority at ≥3 attempts, else medium);
  ≥80% at ≥3 attempts → low-priority "strong, keep practising"; <70% →
  medium "practise more"; 70–79% → no recommendation (performing fine).
- From feedback only: topic reported difficult (Phase 11 signal) in
  **≥2** feedback docs → medium-priority "revisit with worked examples".
- `weak_topics` = topics with high/medium priority recommendations.

Teaching recommendations come only from **confirmed** Phase 11
preferences (≥2 supporting signals, support > opposition): simple
explanations, step-by-step, more practical examples, shorter
explanations, more practice — plus ≥2 "too hard"/"too easy" practice
difficulty notes. Contradictory feedback removes them again.

Where adaptation is applied (behaviour change, not just a report):

- **Assistant chat**: `retrieve_context` also computes recommendations
  and `prepare_prompt` adds an "Adaptive guidance" block (teaching
  lines, recommended difficulty + reason, top weak topics with
  evidence) to the AI provider prompt. The guidance actually used is frozen
  into the session's `preferences_snapshot["adaptive_guidance"]`
  (max 5 lines) for transparency. If the adaptive load fails, chat
  continues with profile/plan/preferences/memory and no adaptive block.
- **Practice generation**: `difficulty:"adaptive"` uses the recommended
  difficulty for the prompt, the saved questions and the response
  (`difficulty_selection:"adaptive"`, `difficulty_reason` explains the
  evidence, e.g. "Recent average is 90% across the last 4 attempts…").
  An explicit easy/medium/hard choice **always overrides** the
  recommendation (`difficulty_selection:"manual"`).
- **UI**: `AdaptiveLearning` panel on the Assistant and Practice pages
  shows the recommended difficulty, reason/evidence, confirmed
  preferences, teaching recommendations and topic recommendations, and
  refreshes after feedback/practice activity.

| Endpoint | Description |
|---|---|
| `GET /api/adaptive/{user_id}` | `{user_id, sufficient_data, recommended_difficulty:"easy|medium|hard|null", difficulty_reason, attempts_reviewed, average_score_percent, score_trend:"improving|declining|steady|insufficient", level_attempts{}, confirmed_preferences[], teaching_recommendations[], weak_topics[], topic_recommendations[{topic, action, reason, priority, evidence{attempts, average_percent, incorrect_attempts, feedback_reports, source}}], feedback_count}`. Unknown user → 200 with `sufficient_data:false` and empty lists (never fabricated). Errors: 503 DB down. No AI provider call. |

Example (struggling learner vs strong learner, same code path):
repeated low SQL scores (avg 30%) + two "explain simply" feedback →
`easy`, SQL high-priority revision, "Use simple explanations…";
consistently high Java scores (avg 90% at medium) → `hard`, Java
low-priority, no weak topics. Verified live against Atlas with
throwaway users (documents cleaned up afterwards) and covered by
`backend/tests/test_adaptive.py`.

Limitations: `is_correct` for MCQ is all-or-nothing (Phase 10), so
"incorrect_attempts" counts any non-100% MCQ attempt even at 90%
average — the average % is the primary signal. Recommendations only
look at the last 20 attempts / 10-attempt difficulty window.
`long_term_memory.strengths` is still not populated; strong topics are
derived live from attempts instead. Session 1 vs Session 5 comparison
dashboard is Phase 13 (below).

## Phase 13 – Session history + Session 1 vs Session 5 comparison

Read-only over the existing collections (`learning_sessions`, `messages`,
`feedback`, `assessment_results`) — **no new collection, no new documents,
no AI provider call**. Every query is scoped by `user_id`; sessions/feedback/
attempts from other users are never mixed in, and missing evidence is
reported as unavailable (count 0 / null / empty), never invented.

Each session detail enriches the stored `learning_sessions` document with:

- `topics_covered`, `started_at`/`last_activity_at` (stored on the session)
- `message_count` — `messages` for (user, session_id)
- `feedback` — entries linked by (user, session_id): count, average rating,
  and the entries (rating/comment/topic). The Assistant page now passes its
  current `session_id` with feedback, so new feedback links to its session;
  older unlinked feedback simply does not appear per-session.
- `assessments` — attempts linked by session_id: count, average % (Phase 10
  backend marks), correct/incorrect, topics and difficulties practised.
  Note: the normal practice flow stores `session_id: null` on questions/
  attempts (Phase 10 behaviour, unchanged), so those attempts count toward
  the cumulative difficulty below but not toward a single session's
  linked-attempt summary. There is no fabricated attribution.
- `explanation_style` + `adaptive_guidance` — frozen in
  `preferences_snapshot` by Phases 9/12 (the style/guidance actually used).
- `recommended_difficulty` — Phase 12 snapshots freeze guidance *lines*, not
  a difficulty, so this is **recomputed** with the Phase 12 engine from the
  student's real attempts timestamped up to that session's last activity
  (`source:"recomputed_from_attempts_up_to_session_end"`). Fewer than 3 such
  attempts → `sufficient_data:false`, `recommended_difficulty:null`.

| Endpoint | Description |
|---|---|
| `GET /api/sessions/{user_id}` | `{user_id, count, sessions:[detail…]}` in chronological order (session_number asc). Unknown user → 200 `count:0, sessions:[]`. Errors: 503 DB down. |
| `GET /api/sessions/{user_id}/{session_number}` | One session's detail (same shape). Absent for this user → 404 `Session N was not found for this user.` |
| `GET /api/sessions/{user_id}/compare?first=1&second=5` | `{user_id, first_session_number, second_session_number, available, missing_sessions:[…], session_a, session_b, changes:[…]}`. `available` is true only when **both** sessions exist; otherwise the missing ones are named (e.g. `"Session 5 was not found for this user."`) and the existing one is still returned. `changes` are factual diffs citing stored evidence (style/guidance differences, feedback counts + quoted Session-B comments, linked-attempt averages with attempt counts, new topics practised) — no improvement claim is made without both linked averages, and even then only the two averages are stated. |

Example (abbreviated): a learner whose Session 1 snapshot has no guidance
and no linked feedback, but whose Session 5 snapshot froze
`"Use simple explanations in short sentences."` after two submitted
feedback comments ("Too complicated, explain simply.", rating 2/5), returns
`available:true` with changes including *"Adaptive guidance appeared in
Session 5 (none was recorded in Session 1): Use simple explanations in short
sentences."* and *"Feedback submitted during the session: 0 entries in
Session 1 vs 2 in Session 5."* Session 1 difficulty is `null` (only 2
attempts existed by then); Session 5 recomputes to `hard` from the stronger
cumulative attempts — all from stored documents, verified live against
Atlas with a throwaway user (cleaned up afterwards) and covered by
`backend/tests/test_sessions.py`.

Frontend: the History page (`/history`) shows the session timeline with
per-session topics/attempts/feedback/difficulty, expandable details fetched
from the detail endpoint, and a Session 1 vs Session 5 side-by-side table
(session selectors default to 1 and 5) plus the backend's evidence-backed
change list. No sample data is shown anywhere on the page.

Limitations: per-session practice summaries only include attempts whose
stored `session_id` matches the session (see note above); guidance lines in
snapshots are capped at 5 (Phase 12); sessions are created only by assistant
chat turns, so a comparison needs the student to actually hold separate
conversations ("New conversation" increments the session number).

## Onboarding flow (run both servers)

```powershell
# Terminal 1
cd D:\Vilnder\backend; .\venv\Scripts\Activate.ps1; uvicorn app.main:app --reload --port 8000
# Terminal 2
cd D:\Vilnder\frontend; npm run dev
```
Open `http://localhost:5173/onboarding`: first visit creates the demo
profile (POST); reopening loads it from MongoDB in edit mode (PUT).
Success navigates to the dashboard with a confirmation banner.
