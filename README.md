# PrepMate AI – Personal Placement Preparation Sidekick

AI-powered placement preparation assistant that remembers a student's
preferences, strengths, weak areas and feedback in MongoDB, and adapts
teaching style, explanations and practice recommendations in later sessions.

> Built progressively in phases. Each phase is committed separately
> only after it works. See `docs/ARCHITECTURE.md`.

## Status

- [x] Phase 1 – Project initialization and folder structure (current)
- [x] Phase 2 – React frontend setup (UI preview with sample data)
- [x] Phase 3 – FastAPI backend setup (foundation: root + health endpoints, CORS)
- [x] Phase 4 – MongoDB connection and database structure (PyMongo; real Atlas connected)
- [x] Phase 5 – Student onboarding and profile management (form + POST/GET/PUT /api/profile, MongoDB `student_profiles`)
- [x] Phase 6 – AI provider integration (backend service + POST /api/ai/generate; originally Gemini, replaced in Phase 15)
- [x] Phase 7 – LangGraph agent workflow (understand → clarity check → follow-up or AI response)
- [x] Phase 8 – Personalized learning plan (AI-generated from real profile + LangGraph subgraph, saved to `learning_plans`, approve/update)
- [x] Phase 9 – Learning assistant (personalized tutor chat from real profile + latest plan, session history saved to MongoDB)
- [x] Phase 10 – Practice and answer evaluation (AI-generated MCQ/short-answer questions, backend-verified scoring, saved attempts + history)
- [x] Phase 11 – Feedback and persistent memory (deterministic preference extraction from real feedback; assistant reads saved memory as context)
- [x] Phase 12 – Adaptive learning behaviour (deterministic recommendations from real feedback, preferences, memory and practice scores; assistant teaching + practice difficulty adapt, manual choice always wins)
- [x] Phase 13 – Session history and Session 1 vs Session 5 comparison (real stored sessions, snapshots, feedback and attempts; missing data shown as unavailable, never invented)
- [x] Phase 14 – Final testing, bug fixing and technical verification (full suites + live E2E verified; stale sample-data labels corrected; hackathon write-up/demo script intentionally NOT in this phase)
- [x] Phase 15 – OpenRouter free models (OpenAI-compatible HTTP via httpx; free `:free` models only, never paid fallback; `GET /api/ai/status` reports config + reachability honestly); later restored Gemini as selectable provider (`AI_PROVIDER=gemini`) — note `gemini-2.5-flash` was retired for new users (404), default is now `gemini-3.5-flash-lite`

## Tech Stack

| Layer | Technology |
|---|---|
| Frontend | React + Vite + CSS |
| Backend | Python + FastAPI + Pydantic |
| AI Agent | LangGraph (workflow, state, conditional routing) |
| LLM | OpenRouter (free `:free` models) or Google Gemini — selected by `AI_PROVIDER` in `backend/.env`, backend-only services |
| Database | MongoDB Atlas via PyMongo |
| Config | `.env` (never committed) |

## Prerequisites (verified for Phase 1)

- Python 3.11+ (development machine: 3.13.5)
- Node.js 18+ / npm (development machine: Node 22.17.1, npm 10.9.2)
- Git 2.x (development machine: 2.51.0)
- VS Code (recommended)
- MongoDB Atlas account – needed in Phase 4, not Phase 1
- OpenRouter account + free API key, OR a Google Gemini API key – needed for AI generation; only the key for your chosen `AI_PROVIDER` is required

## Quick Start

Create your local secrets file first (never commit it):

```powershell
Copy-Item .env.example backend\.env
# then edit backend\.env locally: AI_PROVIDER + your real key for that provider
# (OPENROUTER_API_KEY or GEMINI_API_KEY), plus MONGODB_URI / AUTH_SECRET_KEY
```

Backend (terminal 1):

```powershell
cd D:\Vilnder\backend
python -m venv venv            # once
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Frontend (terminal 2):

```powershell
cd D:\Vilnder\frontend
npm install                     # once
npm run dev                     # http://localhost:5173
```

Then complete Onboarding once to create the demo profile. AI features
(plan/assistant/practice generation) need the active provider's key in
`backend/.env`: either `AI_PROVIDER=openrouter` with
`OPENROUTER_API_KEY` (free `:free` model; default
`google/gemma-4-31b-it:free`; paid models are rejected, never fallback),
or `AI_PROVIDER=gemini` with `GEMINI_API_KEY` (default
`GEMINI_MODEL=gemini-3.5-flash-lite` — older `gemini-2.5-flash` now 404s
for new users). Without a working key they return an honest 503 and save
nothing, while profile, feedback/memory, adaptive recommendations
(from stored attempts), deterministic MCQ evaluation and session history
still work.

Tests:

```powershell
cd D:\Vilnder\backend; .\venv\Scripts\python.exe -m pytest tests -q
cd D:\Vilnder\frontend; npm run build
```

Full commands: `docs/ARCHITECTURE.md` → "Setup Commands (Windows)".

## Repository Layout

```text
frontend/   React + Vite app (Phase 2)
backend/    FastAPI app (Phase 3+)
docs/       Architecture, database and agent design
.env.example  Secret names only (no real keys)
.gitignore
README.md
```

## Security & Authentication

- `.env` is git-ignored. API keys live only in the backend environment.
- React code never contains `OPENROUTER_API_KEY`.
- All student data is isolated by `user_id` in MongoDB.
- **Accounts (final corrections):** Register/Login/Logout with bcrypt-hashed
  passwords (never plain text) and signed JWT bearer tokens
  (`AUTH_SECRET_KEY` in `backend/.env` only — see `.env.example`; generate
  with `python -c "import secrets; print(secrets.token_urlsafe(48))"`).
  Every user-specific API takes the effective user from the verified token;
  another student's id returns 403, missing/invalid token returns 401.
  All app pages are behind login; Logout clears the token and returns to
  the landing page. There is **no hardcoded/default account**.
- **Legacy demo data:** records under the old `dev-user-001` id were not
  deleted or reassigned. New accounts start with their own real (initially
  empty) data; `dev-user-001` documents remain in MongoDB untouched.

## Demo Goal

Session 1: student says "lengthy explanations are difficult, use simple
examples and more practice". That feedback is stored in MongoDB.
By Session 5 the same student receives shorter, example-led teaching
and more practice questions — retrieved from real stored memory,
shown on the Session 1 vs Session 5 comparison page.

## Adaptive learning (Phase 12)

PrepMate now changes behaviour from the student's real stored history —
deterministically, with no AI guesswork and no made-up data:

- `GET /api/adaptive/{user_id}` reviews the last 20 practice attempts
  (difficulty uses the last 10), confirmed Phase 11 preferences/memory,
  and feedback-reported difficult topics, and returns a recommended
  difficulty with its reason and evidence, teaching recommendations
  (e.g. "Use simple explanations in short sentences"), and per-topic
  revision recommendations. Fewer than 3 scored attempts → honest
  `sufficient_data:false`, no difficulty guess.
- The assistant applies that guidance in its prompt (and freezes the
  guidance actually used in the session's `preferences_snapshot`), so a
  student who repeatedly asked for simple explanations gets them.
- Practice generation accepts `difficulty:"adaptive"` — PrepMate uses
  the recommended difficulty and explains why — while an explicit
  Easy/Medium/Hard choice always overrides the recommendation.

Rules: average <50% → Easy + revise weak topics; average ≥80% → step one
level up from the level mostly attempted; 50–79% → keep that level.
Topic recommendations need ≥2 attempts or ≥2 feedback reports.
See `docs/API.md` (Phase 12), `docs/DATABASE.md`, `docs/AGENT_WORKFLOW.md`.
Session 1 vs Session 5 comparison dashboard is Phase 13.

## Session history & Session 1 vs Session 5 (Phase 13)

The History page now shows the student's real saved sessions from
MongoDB — no sample rows. Each session card shows its date, topics
studied, messages, linked practice performance, feedback submitted
during that session, the explanation style/guidance recorded in its
snapshot, and the difficulty recommended at that time. Expanding a
session loads its full detail from the backend.

The comparison section defaults to **Session 1 vs Session 5** and puts
the two stored sessions side by side (explanation preference, teaching
style, topics practised, assessment performance, recommended
difficulty, feedback, adaptive guidance), followed by a short
evidence-backed explanation of what changed — e.g. guidance that
appeared in Session 5's snapshot, the feedback comments stored during
Session 5, and both sessions' linked-attempt averages with their attempt
counts. If Session 5 (or any compared session) does not exist yet, the
page says exactly which session is missing instead of showing invented
progress. Recommended difficulty per session is recomputed with the
Phase 12 rules from real attempts up to that session and is shown only
when at least 3 attempts existed by then.

Data comes from the existing collections only (`learning_sessions`,
`messages`, `feedback`, `assessment_results`) via
`GET /api/sessions/{user_id}`, `GET /api/sessions/{user_id}/{session_number}`
and `GET /api/sessions/{user_id}/compare?first=1&second=5` — strictly
scoped per user, read-only, no AI provider call. See `docs/API.md` (Phase 13).
