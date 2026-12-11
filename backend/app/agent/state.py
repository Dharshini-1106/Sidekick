"""LangGraph agent state (Phase 7).

The state is one plain dict (TypedDict) that every node reads from and
writes partial updates back to, like a shared form passed along a
workflow. It deliberately contains ONLY what this first workflow needs:
no profile data, no conversation history, no memory — those arrive in
later phases. Nothing here is stored in MongoDB in Phase 7.
"""

from typing import TypedDict


class AgentState(TypedDict):
    user_id: str
    user_message: str

    detected_intent: str
    student_goal: str
    missing_information: list[str]

    needs_clarification: bool
    follow_up_question: str

    response: str
    next_action: str

    error: str


def initial_state(user_id: str, user_message: str) -> AgentState:
    """Create a fresh state with safe empty defaults for one chat request."""
    return {
        "user_id": user_id,
        "user_message": user_message,
        "detected_intent": "",
        "student_goal": "",
        "missing_information": [],
        "needs_clarification": False,
        "follow_up_question": "",
        "response": "",
        "next_action": "",
        "error": "",
    }


class LearningPlanState(TypedDict):
    """State for the Phase 8 plan-generation subgraph (separate from chat)."""

    user_id: str
    duration_weeks: int | None
    profile: dict | None
    plan: dict | None
    follow_up_question: str
    error: str


class AssistantState(TypedDict):
    """State for the Phase 9 learning-assistant workflow.

    One turn = one invoke. `profile`/`learning_plan` are the student's
    real MongoDB documents (or None when unavailable — never invented).
    `recent_messages` holds the last few messages of THIS session only,
    loaded before the current turn is saved.
    """

    user_id: str
    session_id: str
    user_message: str
    profile: dict | None
    learning_plan: dict | None
    recent_messages: list[dict]
    learning_preferences: dict | None
    memory: dict | None
    adaptive_context: str
    adaptive_recommendations: dict | None
    detected_intent: str
    detected_topic: str
    needs_clarification: bool
    follow_up_question: str
    explanation_style_used: str
    relevant_learning_plan_topic: str
    prompt: str
    response: str
    next_suggested_action: str
    error: str


class PracticeState(TypedDict):
    """State for the Phase 10 practice workflows (one shape, two graphs).

    Generation graph uses topic/difficulty/question_type/count ->
    profile/learning_plan (loaded context) -> questions (saved docs,
    backend-only fields included; routes strip them before responding).
    Evaluation graph uses question_id/answer -> question (loaded doc,
    owner-scoped) -> result (marks/feedback computed on the backend).
    """

    user_id: str
    session_id: str
    topic: str
    difficulty: str
    resolved_difficulty: str
    difficulty_selection: str
    difficulty_reason: str
    adaptive_recommendations: dict | None
    question_type: str
    count: int
    profile: dict | None
    learning_plan: dict | None
    questions: list[dict]
    question_id: str
    answer: str
    question: dict | None
    result: dict | None
    error: str
