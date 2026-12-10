"""LangGraph nodes for the Phase 7 workflow.

Each node receives the shared state dict and returns a SMALL dict of the
fields it updates (LangGraph merges them into the state). Nodes never
raise for expected problems (missing Gemini key, provider failure) —
they record an outcome in state so the API layer can answer cleanly.

Node 1 understand_request : deterministic, rule-based reading of the
                            message. No AI call, so it cannot invent
                            facts and is fully testable offline.
Node 2 check_clarity      : decides whether important information is
                            missing; prepares the follow-up question.
Node 3 ask_follow_up      : (routing branch) puts the follow-up
                            question into `response` for the chat UI.
Node 4 generate_response  : (routing branch) asks Gemini — via the
                            existing GeminiService — for a helpful,
                            placement-focused answer.
"""

import re

from app.agent.state import AgentState
from app.services.gemini_service import (
    GeminiNotConfigured,
    GeminiRequestError,
    GeminiService,
)

# Topics PrepMate teaches. Matching is by simple word search, so the
# agent only "knows" a topic when the student actually mentioned it.
KNOWN_TOPICS = [
    "java",
    "python",
    "sql",
    "dsa",
    "aptitude",
    "javascript",
    "c++",
    "react",
    "dbms",
    "operating systems",
]

# Keyword groups for intent detection, checked in this order.
INTENT_KEYWORDS: list[tuple[str, tuple[str, ...]]] = [
    ("practice", ("practice", "quiz", "test me", "mock test", "exercise", "questions to solve")),
    ("learning_plan", ("study plan", "learning plan", "preparation plan", "plan for", "schedule")),
    ("learn_concept", ("explain", "teach", "learn", "understand", "what is", "how does", "how do i")),
    ("interview_prep", ("interview", "hr round", "technical round")),
]


def _detect_intent(message_lower: str) -> str:
    for intent, keywords in INTENT_KEYWORDS:
        if any(keyword in message_lower for keyword in keywords):
            return intent
    return "general_placement"


def _detect_topic(message_lower: str) -> str:
    for topic in KNOWN_TOPICS:
        # Word-boundary-ish match so "java" does not match inside other words.
        if re.search(rf"\b{re.escape(topic)}\b", message_lower):
            # Display form for goals/messages ("sql" -> "SQL", "java" -> "Java").
            return {"sql": "SQL", "dsa": "DSA", "dbms": "DBMS"}.get(topic, topic.capitalize())
    return ""


def _extract_goal(message: str, topic: str) -> str:
    """Pull a goal phrase the student actually stated. "" when none was stated."""
    patterns = [
        r"(?:prepare for|preparing for|want to become|goal is to become|aiming for)\s+(?:a|an|the)?\s*([^.!?]+)",
        r"(?:target role is|my goal is)\s+([^.!?]+)",
    ]
    for pattern in patterns:
        match = re.search(pattern, message, flags=re.IGNORECASE)
        if match:
            goal = match.group(1).strip(" .,-")
            # Trim trailing chatter like "role placement. Explain loops".
            goal = re.split(r"\b(explain|teach|learn|help me|i want to learn)\b", goal)[0].strip(" .,-")
            # "prepare for placement" states no real goal — the word
            # "placement" alone must not count as one.
            if goal and goal.lower() not in {"placement", "placements", "placement preparation"}:
                return goal[:120]
    if topic:
        return f"Prepare {topic} for placement"
    return ""


def understand_request(state: AgentState) -> dict:
    """Node 1: detect intent + goal, list missing information. Never invents facts."""
    message = state.get("user_message", "")
    lowered = message.lower()

    intent = _detect_intent(lowered)
    topic = _detect_topic(lowered)
    goal = _extract_goal(message, topic)

    # Missing-information rules (beginner-simple and predictable):
    # - a concept/practice request needs a topic,
    # - a study-plan request needs a goal or topic to plan around,
    # - anything else needs at least a goal phrase or a topic.
    missing: list[str] = []
    if intent in ("learn_concept", "practice") and not topic:
        missing.append("the specific topic you want to learn or practise")
    elif intent == "learning_plan" and not goal:
        missing.append("your target role or placement goal")
    elif not goal and not topic:
        missing.append("your placement goal or the topic you want to prepare")

    return {
        "detected_intent": intent,
        "student_goal": goal,
        "missing_information": missing,
    }


def check_clarity(state: AgentState) -> dict:
    """Node 2: missing info -> ask a follow-up; clear -> continue to Gemini."""
    missing = state.get("missing_information", [])
    if missing:
        needed = " and ".join(missing)
        question = (
            f"To help you well, could you tell me {needed}? "
            "For example: 'I want to become a Java Developer and learn SQL.'"
        )
        return {
            "needs_clarification": True,
            "follow_up_question": question,
            "next_action": "ask_follow_up",
        }
    return {
        "needs_clarification": False,
        "follow_up_question": "",
        "next_action": "generate_response",
    }


def route_after_clarity(state: AgentState) -> str:
    """Conditional edge function: pick the next node name from the state."""
    return "ask_follow_up" if state.get("needs_clarification") else "generate_response"


def ask_follow_up(state: AgentState) -> dict:
    """Node 3 (branch): the follow-up question becomes the chat response."""
    return {"response": state.get("follow_up_question", ""), "next_action": "ask_follow_up"}


def make_generate_response_node(gemini_service: GeminiService):
    """Build Node 4 bound to one Gemini service instance (enables test doubles)."""

    def generate_response(state: AgentState) -> dict:
        prompt = (
            "You are PrepMate AI, a friendly placement-preparation sidekick for a student.\n"
            f"Student's stated goal: {state.get('student_goal') or 'not stated'}\n"
            f"Detected intent: {state.get('detected_intent')}\n"
            f"Student message: {state.get('user_message', '')}\n\n"
            "Reply helpfully and only about placement preparation. Use simple, "
            "beginner-friendly language with short steps or a tiny example where "
            "useful. Do not assume facts about the student that are not in the "
            "message above. If something important is missing, ask one short "
            "follow-up question instead of guessing."
        )
        try:
            text = gemini_service.generate(prompt)
        except GeminiNotConfigured:
            return {
                "response": "",
                "next_action": "service_unavailable",
                "error": "gemini_not_configured",
            }
        except GeminiRequestError:
            return {
                "response": "",
                "next_action": "service_unavailable",
                "error": "gemini_failed",
            }
        return {"response": text, "next_action": "responded", "error": ""}

    return generate_response


# ---------------------------------------------------------------------------
# Phase 8 learning-plan subgraph nodes.
# Collection access goes through provider callables so production resolves
# MongoDB at call time (after lifespan startup) and tests inject fakes.
# ---------------------------------------------------------------------------

from pymongo.errors import PyMongoError  # noqa: E402

from app.agent.state import LearningPlanState  # noqa: E402
from app.db.mongodb import DatabaseConnectionError  # noqa: E402
from app.services.learning_plan_service import (  # noqa: E402
    DeadlineMissing,
    InvalidPlanOutput,
    ProfileNotFound,
    generate_and_save_plan,
    get_profile_document,
)


def make_retrieve_profile_node(profile_collection_provider):
    """Plan node 1: load the student's real profile, or stop with an error code."""

    def retrieve_profile(state: LearningPlanState) -> dict:
        try:
            profile = get_profile_document(profile_collection_provider(), state["user_id"])
        except ProfileNotFound:
            return {"profile": None, "error": "profile_not_found"}
        except (DatabaseConnectionError, PyMongoError):
            return {"profile": None, "error": "database_unavailable"}
        return {"profile": profile, "error": ""}

    return retrieve_profile


def route_after_retrieve_profile(state: LearningPlanState) -> str:
    """Conditional edge: profile loaded -> generate; otherwise finish."""
    return "generate_and_save_plan" if state.get("profile") else "end_with_error"


def make_generate_and_save_plan_node(gemini_service, profile_collection_provider, plans_collection_provider):
    """Plan node 2: Gemini -> validated JSON -> saved learning_plans document."""

    def generate_and_save(state: LearningPlanState) -> dict:
        try:
            plan = generate_and_save_plan(
                profile_collection_provider(),
                plans_collection_provider(),
                gemini_service,
                state["user_id"],
                state.get("duration_weeks"),
            )
        except DeadlineMissing as exc:
            return {"plan": None, "error": "deadline_missing", "follow_up_question": str(exc)}
        except GeminiNotConfigured:
            return {"plan": None, "error": "gemini_not_configured"}
        except GeminiRequestError:
            return {"plan": None, "error": "gemini_failed"}
        except InvalidPlanOutput:
            return {"plan": None, "error": "invalid_ai_output"}
        except (DatabaseConnectionError, PyMongoError):
            return {"plan": None, "error": "database_unavailable"}
        return {"plan": plan, "error": "", "follow_up_question": ""}

    return generate_and_save
