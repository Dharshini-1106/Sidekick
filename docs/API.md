# PrepMate AI – API Reference

Base URL (from `frontend/src/services/api.js`):
`VITE_API_BASE_URL`, default `http://127.0.0.1:8000/api`.
Interactive docs while the backend runs: `http://127.0.0.1:8000/docs`.

## Phase 3–4

| Endpoint | Description |
|---|---|
| `GET /` | Backend running message |
| `GET /api/health` | App + MongoDB status (`healthy`/`degraded`, `connected`/`not_configured`/`unavailable`) |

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

## Phase 6 – Gemini connectivity test (backend only)

`POST /api/ai/generate` proves the backend can reach Google Gemini.
It is **not** the learning assistant (LangGraph arrives in Phase 7)
and the frontend does not call it yet.

Request:

```json
{"prompt": "Say OK"}
```

Success (200):

```json
{"success": true, "response": "OK", "model": "gemini-2.5-flash"}
```

Errors (generic messages only — no key or provider details leaked):

| Status | Meaning |
|---|---|
| 422 | Prompt missing/blank/over 4000 characters |
| 503 | `GEMINI_API_KEY` not configured on the backend |
| 502 | Gemini request failed (timeout, quota, provider error) |

Configuration (never commit a real key):

1. Get a key at <https://aistudio.google.com/apikey>.
2. Add it **only** to the git-ignored `backend/.env`:
   `GEMINI_API_KEY=<your key>` and optionally `GEMINI_MODEL=gemini-2.5-flash`.
3. Restart the backend. With no key set, the endpoint returns 503 above.
4. Optional live test:
   `$env:RUN_GEMINI_TESTS="1"; python -m pytest tests/test_gemini_live.py -v`
   (normal test runs use a mocked Gemini client and need no key).

Implementation: `backend/app/services/gemini_service.py` (the only place
that uses the `google-genai` SDK; client created lazily, 30s timeout),
`backend/app/api/routes/ai.py`, schemas in `backend/app/schemas/ai.py`.

## Phase 7 – LangGraph agent (first workflow)

`POST /api/agent/chat` runs one LangGraph turn (understand → clarity
check → follow-up question **or** Gemini response). Nothing is stored
and no memory/profile is read yet — see `docs/AGENT_WORKFLOW.md`.

Request: `{"user_id": "dev-user-001", "message": "Help me prepare for placement."}`

Unclear request (200, Gemini not called):

```json
{"detected_intent":"general_placement","student_goal":"","needs_clarification":true,
 "follow_up_question":"To help you well, could you tell me your placement goal or the topic you want to prepare? ...",
 "response":"<same follow-up question>","next_action":"ask_follow_up"}
```

Clear request, e.g. `"I want to prepare for a Java Developer role. Explain Java loops..."`:
200 with `needs_clarification:false`, Gemini-generated `response`,
`next_action:"responded"` — requires `GEMINI_API_KEY` in `backend/.env`;
without it: clean `503`. Blank/over-2000-char messages → `422`.
Provider failure → clean `502`. No keys or internal details are exposed.

## Phase 8 – Personalized learning plan

Built from the student's real MongoDB profile via Gemini (validated
JSON, saved to `learning_plans` as a draft). The student must provide
the preparation duration — it is never guessed.

| Endpoint | Description |
|---|---|
| `POST /api/learning-plan/generate` | Body `{"user_id":"...","duration_weeks":8}` → 201 saved draft plan. Errors: 404 no profile (complete onboarding), 400 follow-up question when duration missing, 503 Gemini not configured / DB down, 502 AI failure or invalid AI JSON, 422 validation. |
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
Gemini in the student's preferred explanation style, validates the reply,
then saves the user + assistant messages (scoped by `user_id`/`session_id`).
Missing profile/plan is not an error — it continues with available data and
invents nothing. A genuinely unclear question gets a follow-up question
(no Gemini call) and that turn is saved too.

| Endpoint | Description |
|---|---|
| `POST /api/assistant/chat` | Body `{"user_id":"...","message":"...","session_id":"optional"}` → 200 `{"session_id","detected_intent","detected_topic","response","explanation_style_used","relevant_learning_plan_topic","next_suggested_action"}`. Omit `session_id` to start a new session (backend generates one and returns it). Errors: 503 Gemini not configured / DB down, 502 Gemini failure or empty/invalid reply (nothing saved), 422 validation (blank or >2000-char message). |

Recent context = last 6 messages of the **same** `user_id` + `session_id`
only. Practice generation, scoring, feedback and long-term memory are
Phases 10–12 — intentionally not in this endpoint.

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
