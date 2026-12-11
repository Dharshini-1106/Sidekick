# PrepMate AI – LangGraph Agent Workflow

## What LangGraph does (beginner version)

LangGraph lets us describe an AI workflow as a **graph**: boxes (nodes)
connected by arrows. A shared dict called the **state** travels through
the boxes; each box reads it and writes back small updates.
**Conditional edges** are arrows that choose the next box based on the
state — that is how the agent decides "ask a question" vs "answer".

## Phase 7 workflow (implemented)

```text
START
  -> understand_request     rule-based: intent + goal + missing info
  -> check_clarity          missing info? -> ask_follow_up -> END
        | no                       (response = follow-up question)
        v
   generate_response        AI provider via configured AI service -> END
```

Files:

| File | Job |
|---|---|
| `backend/app/agent/state.py` | `AgentState` TypedDict + `initial_state()` defaults. Minimal fields only. |
| `backend/app/agent/nodes.py` | Node functions + keyword/topic detection + `route_after_clarity` router. |
| `backend/app/agent/graph.py` | `build_graph(ai_service)` compiles the graph; production `agent_graph` built once at import (no external calls at import). |

### Nodes

1. **understand_request** — detects intent (`learn_concept`, `practice`,
   `learning_plan`, `interview_prep`, `general_placement`), extracts a
   goal phrase the student actually stated, detects a known topic, and
   lists missing information. Rule-based (no AI), so it never invents
   facts. Note: "prepare for placement" alone counts as **no goal**.
2. **check_clarity** — if `missing_information` is non-empty, sets
   `needs_clarification=True` + a follow-up question with an example;
   otherwise allows generation.
3. **ask_follow_up** (branch) — copies the follow-up question into
   `response`, `next_action="ask_follow_up"`. AI provider is not called.
4. **generate_response** (branch) — builds a placement-focused prompt
   from state and calls the configured AI service (`get_ai_service()`:
   Gemini when `AI_PROVIDER=gemini`, else OpenRouter). Missing key →
   `error="ai_not_configured"`; provider failure →
   `error="ai_failed"`; success → `response` text,
   `next_action="responded"`.

### API endpoint

`POST /api/agent/chat` with `{"user_id": "...", "message": "..."}`
(message 1–2000 chars after trimming) returns `detected_intent`,
`student_goal`, `needs_clarification`, `follow_up_question`,
`response`, `next_action`. AI provider errors map to clean generic
503/502 responses. Nothing is stored; no memory is claimed.

Tests: `backend/tests/test_agent.py` (stub AI provider via
`build_graph(stub)` + dependency override for the endpoint).
Live behaviour without a AI provider key: unclear → 200 follow-up;
clear → 503 not configured. Add a real key to `backend/.env` to
enable generated answers (see `docs/API.md` Phase 6 section).

## Phase 9 workflow (implemented)

`build_assistant_graph(...)` in `app/agent/graph.py`, state
`AssistantState`, helpers in `app/services/assistant_service.py`:

```
START -> retrieve_context -> understand_question
              | error -> END
              | unclear -> ask_follow_up -> persist_messages -> END
              | clear   -> prepare_prompt -> generate_answer
                              | error -> END (nothing saved)
                              | ok -> persist_messages -> END
```

- **retrieve_context** loads the real `student_profiles` doc, latest
  `learning_plans` doc, and the last 6 `messages` of this
  `(user_id, session_id)` — all scoped, nothing invented when absent.
- **understand_question** reuses Phase 7 intent logic; topic detection
  checks difficult topics → plan topics → known topics.
- **prepare_prompt** (`build_assistant_prompt`) builds the tutor prompt
  with profile facts, plan summary, style instruction and session history.
- **generate_answer** calls AI provider and validates non-empty output.
- **persist_messages** ensures the `learning_sessions` doc and saves both
  messages — only after success (or a follow-up), never on AI/DB errors.

Endpoint: `POST /api/assistant/chat` (see `docs/API.md`). Tests:
`backend/tests/test_assistant.py` (fake collections covering messages/
sessions, stub AI provider).

## Phase 10 workflows (implemented)

Two small subgraphs share `PracticeState` (`build_practice_*_graph` in
`app/agent/graph.py`, helpers in `app/services/practice_service.py`):

```
generation:  START -> load_context -> generate_and_save_questions -> END
evaluation:  START -> load_question -> evaluate_mcq (MCQ, no AI provider call)
                                   -> evaluate_short (AI provider judgement)
             -> save_assessment -> END        (any node error -> END, nothing saved)
```

- **load_context / load_question** read real MongoDB documents scoped by
  `user_id` (`student_profiles`, `learning_plans`, `practice_questions`).
  Missing profile/plan is fine for generation; a missing or foreign-owned
  question ends evaluation with `question_not_found` (404).
- **generate_and_save_questions** builds the prompt from profile/plan
  context + requested topic/difficulty/type/count, validates AI provider JSON
  with Pydantic (exact count; MCQ = 4 distinct options with the correct
  answer matching one option), then saves to `practice_questions`.
- **evaluate_mcq** is deterministic (normalized exact match; marks are
  all-or-nothing). **evaluate_short** asks AI provider for
  `{is_correct, score_percent, feedback, key_concepts_covered,
  missing_points}`, validates it, and the backend computes
  `marks = max_marks × score_percent / 100` (correct at ≥60%).
- **save_assessment** writes exactly one `assessment_results` document
  per successful submission.

Endpoints: `POST /api/practice/generate`, `POST /api/practice/submit`,
`GET /api/practice/{user_id}/history` (see `docs/API.md`). Tests:
`backend/tests/test_practice.py` (fake collections covering
questions/assessments, stub AI provider).

## Phase 11 feedback + memory (implemented, deterministic — no graph)

Endpoints (`POST /api/feedback`, `GET /api/feedback/{user_id}`,
`GET /api/memory/{user_id}`, `POST /api/memory/{user_id}/refresh`) call
`app/services/memory_service.py` directly: deterministic keyword/structured
signals → confirmed preferences (≥2 supporting signals, support > oppose)
→ one-doc-per-user upserts in `learning_preferences` + `long_term_memory`.
No AI provider and no new graph nodes are involved in extraction.

Assistant integration (context only): the
existing assistant `retrieve_context` node now also loads
`learning_preferences` + `long_term_memory` in a failure-swallowing
optional branch (missing/DB-error → `None`, chat continues normally).
`prepare_prompt` passes them to `build_assistant_prompt`, which adds a
"Student feedback memory" block (confirmed labels, difficult topics,
summary) only when data exists. Phase 12 (below) decides how memory
changes teaching behaviour.

## Phase 12 adaptive learning (implemented, deterministic — no new graph)

`GET /api/adaptive/{user_id}` calls `app/services/adaptive_service.py`
directly (no graph node, no AI provider): it loads the student's real
`learning_preferences`, `long_term_memory`, last 20
`assessment_results` and `feedback`, and computes a difficulty
recommendation (<3 scored attempts in the last-10 window → insufficient,
never a guess; <50% → easy; ≥80% → one level up from the mode level;
else keep mode level), per-topic recommendations (≥2 attempts or ≥2
feedback reports, each with evidence) and teaching recommendations
(Phase 11 confirmed preferences only). See `docs/API.md` for the exact
thresholds. The graph builders gained optional collection providers
(defaulting to the real MongoDB manager) so tests inject fakes.

Assistant graph (`build_assistant_graph`) — adaptive branch inside the
existing nodes, failure-swallowing like the Phase 11 branch:

```
retrieve_context: profile + plan + preferences/memory (Phase 11)
                  + assessments/feedback -> compute_recommendations
                  -> build_assistant_context -> state["adaptive_context"]
                  (load failure clears ONLY the adaptive fields)
prepare_prompt:   build_assistant_prompt(..., adaptive_context=...)
                  -> "Adaptive guidance" prompt block when present
persist_messages: ensure_session(..., adaptive_guidance=[...<=5 lines])
                  -> frozen in preferences_snapshot for transparency
```

Practice generation graph (`build_practice_generation_graph`) —
difficulty resolution in `load_context` before generation:

```
difficulty="adaptive" -> compute_recommendations
                         -> resolved_difficulty + selection + reason
                         (insufficient history -> medium + honest reason)
difficulty="easy|medium|hard" -> manual choice always wins (no lookup
                         needed, no adaptive DB failure can block it)
                         -> generate_and_save_questions uses the resolved
                            difficulty; response reports what was used
```

Both branches degrade safely: assistant chat keeps working without the
adaptive block; practice with `difficulty:"adaptive"` returns 503 and
saves nothing if the adaptive lookup's database is down (a manual
difficulty never touches that lookup). Tests:
`backend/tests/test_adaptive.py` (two contrasting histories produce
opposite recommendations; manual override; insufficient-history
fallback; DB-failure 503 with nothing generated).

## Phase 13 session history + comparison (implemented, read-only — no graph)

No LangGraph change: `app/services/session_history_service.py` assembles
each stored `learning_sessions` document with its linked real activity,
strictly scoped by `user_id` (`messages` count; `feedback` by
`(user_id, session_id)`; `assessment_results` by session_id for the
per-session summary). The snapshot fields frozen by earlier phases are
the teaching evidence — `explanation_style` (Phase 9) and
`adaptive_guidance` lines actually applied (Phase 12) — so history shows
what was used *that day*, never rewritten. Per-session recommended
difficulty is not stored anywhere, so it is recomputed with the Phase 12
`compute_recommendations` engine over attempts timestamped up to the
session's `last_activity_at` (null when <3 such attempts; labelled
`recomputed_from_attempts_up_to_session_end` in the API).

Endpoints (`app/api/routes/sessions.py`, registered in `main.py`):
`GET /api/sessions/{user_id}` (chronological, empty list for unknown
users), `GET /api/sessions/{user_id}/{session_number}` (404 when absent),
`GET /api/sessions/{user_id}/compare?first=1&second=5` (`available` only
when both exist; missing sessions are named; `changes` cites stored
evidence — snapshot differences, feedback counts/comments, linked-attempt
averages with counts, new topics — and never claims improvement without
both linked averages). DB failures map to generic 503. The Assistant
page's feedback form now also sends the current `session_id` (Phase 11
schema already accepted it), so new feedback links to its session;
practice attempts keep their Phase 10 `session_id: null` behaviour and
are used only cumulatively for difficulty, never attributed to a session
they were not linked to. Tests: `backend/tests/test_sessions.py`.

## Authentication layer (final corrections — no workflow change)

All LangGraph workflows are unchanged. Identity is enforced at the HTTP
boundary: `routes/auth.py::get_current_user` verifies the PyJWT bearer
token (HS256, `AUTH_SECRET_KEY`, exp claim) and each protected route
passes the resulting user_id into the graph state via
`require_matching_user` (supplied id for another student → 403). The
graphs/services still receive a plain `user_id` string exactly as before,
so assistant/practice/memory/adaptive behaviour is identical — only its
source changed (token, not client claim). Practice generation additionally
accepts an optional student-chosen `session_id` stored on questions and
copied to assessments for honest per-session attribution.
`AUTH_REQUIRED=false` (test suite only) makes `get_current_user` return
None and routes fall back to the supplied user_id.

## Phase 14 verification (no workflow change)

Final testing/bug-fixing only: no graph, node, or endpoint behaviour was
changed. Verified by the 173-test backend suite (AI provider stubbed), the
frontend production build, and a live Atlas end-to-end run with a
throwaway user (profile → feedback → memory → adaptive → sessions/
compare, plus deterministic MCQ evaluation). Live AI provider generation
(plan/assistant/practice) could not be verified end-to-end because the
configured Google project returns `403 PERMISSION_DENIED` (billing);
those paths return honest 502s, save nothing, and are covered by mocked
tests. Stale "Phase 2 preview / arrives later" UI labels on the landing,
dashboard, progress, sidebar and topbar were corrected to state plainly
which pages use labelled sample data vs real records.

## Not implemented yet (future phases, by design)

- Authentication

The graph is modular: future nodes can be inserted between
`check_clarity` and `generate_response` and routed with the same
conditional-edge pattern without rewriting existing nodes.
