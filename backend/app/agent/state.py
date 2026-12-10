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
