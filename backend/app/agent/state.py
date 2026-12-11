"""LangGraph agent state (Phase 7).

The state is one plain dict (TypedDict) that every node reads from and
writes partial updates back to, like a shared form passed along a
workflow. It deliberately contains ONLY what this first workflow needs:
no profile data, no conversation history, no memory — those arrive in
later phases. Nothing here is stored in MongoDB in Phase 7.
"""

from typing import TypedDict


class AgentState(TypedDict):
    # Who sent the message and what they said (inputs, set by the API route).
    user_id: str
    user_message: str

    # Filled by the understand_request node.
    detected_intent: str  # e.g. "learn_concept", "learning_plan", "practice"
    student_goal: str  # goal phrase found in the message, "" when not stated
    missing_information: list[str]  # important things the message did not say

    # Filled by check_clarity / ask_follow_up nodes.
    needs_clarification: bool
    follow_up_question: str

    # Filled by generate_response (or ask_follow_up for the question text).
    response: str
    next_action: str  # "ask_follow_up" | "responded" | "service_unavailable"

    # Internal outcome code so the API route can map errors to HTTP
    # statuses without exposing details: "" | "gemini_not_configured" | "gemini_failed"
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
    duration_weeks: int | None  # explicitly provided by the student, else None
    profile: dict | None  # real student_profiles document, loaded by node 1
    plan: dict | None  # saved learning_plans document, produced by node 2
    follow_up_question: str  # set when the duration is missing
    # "" | "profile_not_found" | "deadline_missing" | "gemini_not_configured"
    # | "gemini_failed" | "invalid_ai_output" | "database_unavailable"
    error: str


class AssistantState(TypedDict):
    """State for the Phase 9 learning-assistant workflow.

    One turn = one invoke. `profile`/`learning_plan` are the student's
    real MongoDB documents (or None when unavailable — never invented).
    `recent_messages` holds the last few messages of THIS session only,
    loaded before the current turn is saved.
    """

    user_id: str
    session_id: str  # resolved by the service (provided or generated)
    user_message: str
    profile: dict | None
    learning_plan: dict | None
    recent_messages: list[dict]  # [{"role": ..., "content": ...}, ...] oldest-first
    # Phase 11: feedback-derived context (read-only; None when unavailable —
    # the assistant then continues normally and invents nothing)
    learning_preferences: dict | None
    memory: dict | None
    # Phase 12: adaptive guidance computed from real attempts/feedback
    adaptive_context: str  # formatted prompt block, "" when no data
    adaptive_recommendations: dict | None
    detected_intent: str
    detected_topic: str
    needs_clarification: bool
    follow_up_question: str
    explanation_style_used: str
    relevant_learning_plan_topic: str
    prompt: str  # internal: built by prepare node, never returned by the API
    response: str
    next_suggested_action: str
    # "" | "gemini_not_configured" | "gemini_failed" | "invalid_response"
    # | "database_unavailable"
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
    # Optional real session the generated questions belong to (chosen by
    # the student from their own sessions); "" = not linked to a session.
    session_id: str
    # generation inputs
    topic: str
    difficulty: str  # requested: easy|medium|hard|adaptive
    # Phase 12: resolved difficulty actually used + why (manual choices win)
    resolved_difficulty: str
    difficulty_selection: str  # "manual" | "adaptive"
    difficulty_reason: str
    adaptive_recommendations: dict | None
    question_type: str  # "mcq" | "short_answer"
    count: int
    profile: dict | None
    learning_plan: dict | None
    questions: list[dict]
    # evaluation inputs/outputs
    question_id: str
    answer: str
    question: dict | None
    result: dict | None
    # "" | "question_not_found" | "invalid_submission" | "gemini_not_configured"
    # | "gemini_failed" | "invalid_ai_output" | "database_unavailable"
    error: str
