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
