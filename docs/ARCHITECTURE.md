# PrepMate AI – Architecture (Phase 1)

## 1. System Overview

```text
Student (Browser)
      |
      v
React + Vite Frontend  --HTTP/JSON-->  FastAPI Backend
 (pages, components,                    (routes, validation,
  API service layer)                     services, LangGraph)
                                              |         |
                                              |         +--> AI provider API (AI content)
                                              +------------> MongoDB Atlas (memory, plans,
                                                                 sessions, feedback, scores)
```

Simple rule for beginners:
- **Frontend asks and displays.** It never holds API keys.
- **Backend thinks and remembers.** It validates input, calls AI provider,
  runs the LangGraph workflow, and reads/writes MongoDB.
- **MongoDB is the real memory.** If it is not saved there, PrepMate
  does not claim to remember it.

## 2. Folder Structure (created in Phase 1)

```text
D:\Vilnder\                     <- Git repo root (rename folder to prepmate-ai if you like)
|-- .gitignore
|-- .env.example                <- secret names only, copy to .env locally
|-- README.md
|-- docs\
|   |-- ARCHITECTURE.md         <- this file
|   |-- DATABASE.md             <- collections design
|   `-- AGENT_WORKFLOW.md       <- LangGraph nodes + routing design
|-- frontend\                   <- Phase 2: Vite React app goes here
|   |-- public\
|   `-- src\
|       |-- main.jsx            (Phase 2)
|       |-- App.jsx             (Phase 2)
|       |-- pages\              Landing, Onboarding, Dashboard, Assistant,
|       |                       LearningPlan, Practice, Feedback,
|       |                       Progress, SessionHistory, SessionComparison
|       |-- components\         Navbar, Cards, ProgressBar, ChatBox, ...
|       |-- services\           api.js - single place that calls backend
|       `-- context\            StudentContext (logged-in demo student)
`-- backend\                    <- Phase 3+: FastAPI app goes here
    |-- requirements.txt        (Phase 3)
    |-- app\
    |   |-- main.py             FastAPI entrypoint, CORS, routers
    |   |-- api\routes\         students.py plans.py chat.py practice.py
    |   |                       feedback.py sessions.py progress.py
    |   |-- core\               config.py (reads .env), security notes
    |   |-- schemas\            Pydantic request/response models (validation)
    |   |-- models\             plain dict shapes / constants for Mongo docs
    |   |-- db\                 mongo.py (PyMongo client, Phase 4)
    |   |-- services\           memory_service.py, plan_service.py,
    |   |                       practice_service.py, feedback_service.py
    |   |-- agent\              graph.py + state.py + nodes.py (Phase 7 implemented:
    |   |                       understand -> clarity -> follow-up | AI provider response;
    |   |                       Phase 8 adds retrieve_profile -> generate_and_save_plan subgraph)
    |   `-- utils\              errors.py, time.py
    `-- tests\                  pytest backend tests (Phase 14)
```

Empty folders contain `.gitkeep` so Git tracks the structure.
Files above marked "(Phase N)" are intentionally **not** created yet.

## 3. Page -> Backend Mapping (built in later phases)

| Frontend Page | Backend Route (planned) | Phase |
|---|---|---|
| Landing | static | 2 |
| Onboarding | `POST /api/students`, `GET /api/students/{user_id}` | 5 |
| Dashboard | `GET /api/students/{user_id}/summary` | 5, 13 |
| Learning Assistant | `POST /api/chat` (LangGraph) | 7, 9 |
| Learning Plan | `GET/POST /api/plans`, approve changes | 8 |
| Practice | `POST /api/practice/generate`, `/submit` | 10 |
| Feedback | `POST /api/feedback` | 11 |
| Progress | `GET /api/progress/{user_id}` | 10, 13 |
| Session History | `GET /api/sessions?user_id=` | 13 |
| Session 1 vs 5 | `GET /api/sessions/compare?user_id=` | 13 |

## 4. Prerequisites

| Tool | Minimum | Why | Check command |
|---|---|---|---|
| Python | 3.11+ | FastAPI backend, LangGraph | `python --version` |
| Node.js + npm | 18+ | React/Vite frontend | `node --version; npm --version` |
| Git | 2.x | GitHub history | `git --version` |
| VS Code | latest | Editor | `code --version` |
| MongoDB Atlas | free tier | Real persistent memory | Phase 4 setup |
| OpenRouter API key (free) | openrouter.ai account | AI teaching content via free `:free` models only | Phase 15 setup |

Verified on this machine: Python 3.13.5, Node v22.17.1, npm 10.9.2,
Git 2.51.0.windows.1. All good for Phase 1.

## 5. Setup Commands (Windows / PowerShell)

```powershell
# Secrets (once): copy the template and fill in real values locally.
# NEVER commit backend/.env (git-ignored).
Copy-Item D:\Vilnder\.env.example D:\Vilnder\backend\.env

# Backend (terminal 1), from D:\Vilnder\backend:
python -m venv venv            # once
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

# Frontend (terminal 2), from D:\Vilnder\frontend:
npm install                     # once
npm run dev                     # http://localhost:5173
```

> PowerShell may block `Activate.ps1` on first use. Fix once:
> `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` then retry.

## 6. Environment & Safety

- Copy `.env.example` -> `backend/.env` locally in **root** (and/or `backend/.env`
  when Phase 3 defines loading). `.env` is git-ignored.
- Authentication secrets are backend-only env vars in `backend/.env`:
  `AUTH_SECRET_KEY` (long random, JWT HS256 signing), 
  `ACCESS_TOKEN_EXPIRE_MINUTES` (default 1440), `AUTH_REQUIRED` (default on;
  `false` only for the automated tests). Passwords are bcrypt-hashed in
  the `users` collection; tokens carry only `sub/email/name/iat/exp`.
  There is no hardcoded/default account, and pre-auth records under the
  legacy `dev-user-001` id are left untouched (not deleted/reassigned).
- `OPENROUTER_API_KEY` and `MONGODB_URI` are backend-only secrets.
  Phase 15: only `backend/app/services/openrouter_service.py` uses the key
  (OpenAI-compatible HTTP via httpx to
  `https://openrouter.ai/api/v1/chat/completions`, Bearer header,
  `X-Title: PrepMate AI`, 60s default timeout). Only free models are
  callable: the configured `OPENROUTER_MODEL` must end in `:free`
  (default `google/gemma-4-31b-it:free`, verified against the live
  OpenRouter models list) and non-free models are rejected — there is
  no paid fallback. Alternatively `AI_PROVIDER=gemini` routes the same
  `generate()` interface to `backend/app/services/gemini_service.py`
  (official `google-genai` SDK; `GEMINI_API_KEY`/`GEMINI_MODEL`, default
  `gemini-3.5-flash-lite` — `gemini-2.5-flash` was retired for new users
  and returns 404). Both providers are selected centrally by
  `get_ai_service()`; routes `POST /api/ai/generate` and
  `GET /api/ai/status` return generic errors / honest config signals
  without keys or provider details. Real keys live only in git-ignored
  `backend/.env`.
- Frontend only gets `VITE_API_BASE_URL` (a public URL, no secret).
- Every Mongo query filters by `user_id` / `session_id` – no cross-student data.
- Pydantic schemas validate all backend input (Phase 3+).
- Significant learning-plan changes require user approval in UI (Phase 8).
- AI-generated teaching text is labelled separately from the verified
  practice evaluation result (score computed server-side, Phase 10).

## 7. Phase Plan & Commit History

One phase at a time. Commit only after that phase is tested.
Never one giant commit.

1. `chore: initialize project structure`        <- Phase 1 (this phase)
2. `feat: create React frontend setup`
3. `feat: create FastAPI backend setup`
4. `feat: integrate MongoDB database`
5. `feat: add student onboarding`
6. `feat: integrate AI provider API`
7. `feat: implement LangGraph workflow`
8. `feat: generate personalized learning plan`
9. `feat: add AI learning assistant`
10. `feat: add practice and answer evaluation`
11. `feat: add feedback and persistent memory`
12. `feat: implement adaptive learning`
13. `feat: add session history and comparison dashboard`
14. Phase 14: final testing/bug-fixing/verification (no new feature;
    actual commit history is in `git log` — messages above are the plan)
14. `test: add backend and frontend tests` + `docs: add project documentation`
