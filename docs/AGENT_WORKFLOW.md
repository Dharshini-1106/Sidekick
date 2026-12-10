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
   generate_response        Gemini via GeminiService -> END
```

Files:

| File | Job |
|---|---|
| `backend/app/agent/state.py` | `AgentState` TypedDict + `initial_state()` defaults. Minimal fields only. |
| `backend/app/agent/nodes.py` | Node functions + keyword/topic detection + `route_after_clarity` router. |
| `backend/app/agent/graph.py` | `build_graph(gemini_service)` compiles the graph; production `agent_graph` built once at import (no external calls at import). |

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
   `response`, `next_action="ask_follow_up"`. Gemini is not called.
4. **generate_response** (branch) — builds a placement-focused prompt
   from state and calls the existing `GeminiService`. Missing key →
   `error="gemini_not_configured"`; provider failure →
   `error="gemini_failed"`; success → `response` text,
   `next_action="responded"`.

### API endpoint

`POST /api/agent/chat` with `{"user_id": "...", "message": "..."}`
(message 1–2000 chars after trimming) returns `detected_intent`,
`student_goal`, `needs_clarification`, `follow_up_question`,
`response`, `next_action`. Gemini errors map to clean generic
503/502 responses. Nothing is stored; no memory is claimed.

Tests: `backend/tests/test_agent.py` (stub Gemini via
`build_graph(stub)` + dependency override for the endpoint).
Live behaviour without a Gemini key: unclear → 200 follow-up;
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
- **generate_answer** calls Gemini and validates non-empty output.
- **persist_messages** ensures the `learning_sessions` doc and saves both
  messages — only after success (or a follow-up), never on AI/DB errors.

Endpoint: `POST /api/assistant/chat` (see `docs/API.md`). Tests:
`backend/tests/test_assistant.py` (fake collections covering messages/
sessions, stub Gemini).

## Phase 10 workflows (implemented)

Two small subgraphs share `PracticeState` (`build_practice_*_graph` in
`app/agent/graph.py`, helpers in `app/services/practice_service.py`):

```
generation:  START -> load_context -> generate_and_save_questions -> END
evaluation:  START -> load_question -> evaluate_mcq (MCQ, no Gemini call)
                                   -> evaluate_short (Gemini judgement)
             -> save_assessment -> END        (any node error -> END, nothing saved)
```

- **load_context / load_question** read real MongoDB documents scoped by
  `user_id` (`student_profiles`, `learning_plans`, `practice_questions`).
  Missing profile/plan is fine for generation; a missing or foreign-owned
  question ends evaluation with `question_not_found` (404).
- **generate_and_save_questions** builds the prompt from profile/plan
  context + requested topic/difficulty/type/count, validates Gemini JSON
  with Pydantic (exact count; MCQ = 4 distinct options with the correct
  answer matching one option), then saves to `practice_questions`.
- **evaluate_mcq** is deterministic (normalized exact match; marks are
  all-or-nothing). **evaluate_short** asks Gemini for
  `{is_correct, score_percent, feedback, key_concepts_covered,
  missing_points}`, validates it, and the backend computes
  `marks = max_marks × score_percent / 100` (correct at ≥60%).
- **save_assessment** writes exactly one `assessment_results` document
  per successful submission.

Endpoints: `POST /api/practice/generate`, `POST /api/practice/submit`,
`GET /api/practice/{user_id}/history` (see `docs/API.md`). Tests:
`backend/tests/test_practice.py` (fake collections covering
questions/assessments, stub Gemini).

## Phase 11 feedback + memory (implemented, deterministic — no graph)

Endpoints (`POST /api/feedback`, `GET /api/feedback/{user_id}`,
`GET /api/memory/{user_id}`, `POST /api/memory/{user_id}/refresh`) call
`app/services/memory_service.py` directly: deterministic keyword/structured
signals → confirmed preferences (≥2 supporting signals, support > oppose)
→ one-doc-per-user upserts in `learning_preferences` + `long_term_memory`.
No Gemini and no new graph nodes are involved in extraction.

Assistant integration (context only, **not** adaptive behaviour): the
existing assistant `retrieve_context` node now also loads
`learning_preferences` + `long_term_memory` in a failure-swallowing
optional branch (missing/DB-error → `None`, chat continues normally).
`prepare_prompt` passes them to `build_assistant_prompt`, which adds a
"Student feedback memory" block (confirmed labels, difficult topics,
summary) only when data exists. Phase 12 will decide how memory changes
teaching behaviour; Phase 11 only makes the memory available.

## Not implemented yet (future phases, by design)

- Adaptive learning behaviour from memory (Phase 12)
- Session 1 vs Session 5 comparison demo (Phase 13)
- Authentication

The graph is modular: future nodes can be inserted between
`check_clarity` and `generate_response` and routed with the same
conditional-edge pattern without rewriting existing nodes.
