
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


How to Run the Project

1. Configure Environment Variables

Copy the example environment file and create your local backend environment file.

Copy-Item .env.example backend\.env

Add the required MongoDB connection string, authentication secret and API key to backend/.env.

Choose the AI provider using AI_PROVIDER:

AI_PROVIDER=openrouter for OpenRouter.

AI_PROVIDER=gemini for Google Gemini.

Use the API key for the provider you selected. Keep your real keys private and never upload them to GitHub.

2. Start the Backend

Open a terminal and run:

cd D:\Vilnder\backend
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

3. Start the Frontend

Open another terminal and run:

cd D:\Vilnder\frontend
npm install
npm run dev

Open the frontend at:

http://localhost:5173

Complete the registration and onboarding process to start using PrepMate AI.

AI-based features require a working API key. Other features such as profile management, saved feedback, learning history and stored progress can work without AI generation.

Main Features

1. Student Profile

Students can register, log in and provide information about their target role, skills, difficult topics and daily study time.

2. Personalized Learning Plan

PrepMate creates a learning plan based on the student's profile and preparation goals. The plan is saved in MongoDB.

3. Learning Assistant

Students can ask questions and learn topics through the AI assistant. It uses their profile, learning plan and saved preferences to provide relevant explanations.

4. Practice and Evaluation

Students can generate practice questions, submit answers and view their results and explanations. Practice attempts are saved for later review.

5. Feedback and Learning Memory

Students can share feedback about explanations and learning activities. Their preferences and difficult topics are saved in MongoDB and used in later sessions.

6. Adaptive Learning

PrepMate uses saved feedback, preferences and practice results to recommend suitable difficulty levels and topics for revision.

For example, if a student prefers simple explanations and performs poorly in a topic, PrepMate can recommend shorter explanations and more practice for that topic.

7. Session History

Students can view their previous learning sessions, including topics studied, practice results and feedback.

8. Session 1 vs Session 5 Comparison

This feature shows how the learning experience changes over multiple sessions.

For example, a student may request simple explanations and more practice during Session 1. In later sessions, PrepMate can use that saved preference to adjust its teaching style and practice recommendations.

The comparison uses actual saved session information. If a session or sufficient practice data is unavailable, the application displays that information instead of showing made-up progress.

Security

API keys and other secrets are stored in the backend .env file.

Passwords are stored as bcrypt hashes.

JWT tokens are used for user authentication.

Protected API endpoints check the logged-in user.

Each student can access only their own information.

The .env file is excluded from Git using .gitignore.

Running Tests

Backend Tests

cd D:\Vilnder\backend
.\venv\Scripts\python.exe -m pytest tests -q

Frontend Build

cd D:\Vilnder\frontend
npm run build

For additional setup instructions and technical details, see the files inside the docs/ folder.

Repository

Source code and development history:

https://github.com/Dharshini-1106/Sidekick