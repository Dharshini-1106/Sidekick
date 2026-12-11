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
# Phase 9 learning-assistant nodes.
# Flow: retrieve_context -> understand_question -> (clarify | prepare_prompt
# -> generate_answer) -> persist_messages -> END. Providers are callables
# resolved at call time (production: MongoDB after lifespan; tests: fakes).
# ---------------------------------------------------------------------------

from app.agent.state import AssistantState  # noqa: E402
from app.services.assistant_service import (  # noqa: E402
    InvalidAssistantResponse,
    build_assistant_prompt,
    detect_topic,
    ensure_session,
    explanation_style_for,
    load_recent_messages,
    new_session_id,
    next_suggested_action,
    relevant_plan_topic,
    save_message,
    validate_assistant_response,
)
from app.services.learning_plan_service import get_latest_plan  # noqa: E402


def make_retrieve_assistant_context_node(
    profile_provider, plans_provider, messages_provider, preferences_provider=None, memory_provider=None,
    assessments_provider=None, feedback_provider=None,
):
    """Node 1: load REAL profile + latest plan + this session's recent messages.

    Missing profile/plan is NOT an error — the assistant continues with
    whatever is available and invents nothing. DB failures are errors.
    Phase 11: learning preferences + long-term memory are loaded too, but
    they are OPTIONAL enhancement context — any failure there yields None
    (continue normally), never an error and never invented preferences.
    Phase 12: recent attempts + feedback are also loaded (optionally) and
    turned into adaptive guidance by the deterministic adaptive service;
    unavailable data simply means no adaptive block in the prompt.
    """

    def retrieve_context(state: AssistantState) -> dict:
        session_id = state.get("session_id") or new_session_id()
        empty_adaptive = {"adaptive_context": "", "adaptive_recommendations": None}
        try:
            profile = profile_provider().find_one({"user_id": state["user_id"]})
            plan = get_latest_plan(plans_provider(), state["user_id"])
            recent = load_recent_messages(messages_provider(), state["user_id"], session_id)
        except (DatabaseConnectionError, PyMongoError):
            return {"session_id": session_id, "profile": None, "learning_plan": None, "recent_messages": [], "learning_preferences": None, "memory": None, **empty_adaptive, "error": "database_unavailable"}

        learning_preferences = None
        memory = None
        try:
            if preferences_provider is not None:
                learning_preferences = preferences_provider().find_one({"user_id": state["user_id"]})
            if memory_provider is not None:
                memory = memory_provider().find_one({"user_id": state["user_id"]})
        except (DatabaseConnectionError, PyMongoError):
            learning_preferences = None
            memory = None

        # Phase 12 adaptive branch is independent: its failure must not
        # discard profile/plan/memory context loaded above.
        adaptive_context = ""
        adaptive_recommendations = None
        try:
            assessments = (
                load_recent_assessments(assessments_provider(), state["user_id"])
                if assessments_provider is not None else []
            )
            feedback_documents = (
                load_feedback_documents(feedback_provider(), state["user_id"])
                if feedback_provider is not None else []
            )
            if assessments or feedback_documents or learning_preferences or memory:
                adaptive_recommendations = compute_recommendations(
                    learning_preferences, memory, assessments, feedback_documents
                )
                adaptive_context = build_assistant_context(adaptive_recommendations)
        except (DatabaseConnectionError, PyMongoError):
            adaptive_context = ""
            adaptive_recommendations = None

        return {
            "session_id": session_id,
            "profile": profile,
            "learning_plan": plan,
            "recent_messages": recent,
            "learning_preferences": learning_preferences,
            "memory": memory,
            "adaptive_context": adaptive_context,
            "adaptive_recommendations": adaptive_recommendations,
            "error": "",
        }

    return retrieve_context


def understand_assistant_question(state: AssistantState) -> dict:
    """Node 2: intent/topic + genuine-clarity check (reuses Phase 7 logic)."""
    phase7 = understand_request({"user_message": state.get("user_message", "")})  # type: ignore[arg-type]
    topic = detect_topic(state.get("user_message", ""), state.get("profile"), state.get("learning_plan"))
    missing = list(phase7.get("missing_information", []))
    if topic and phase7.get("detected_intent") in ("learn_concept", "practice", "general_placement", "interview_prep"):
        missing = []  # a named topic is enough to teach around
    needs_clarification = bool(missing)
    follow_up = ""
    if needs_clarification:
        follow_up = (
            f"To explain this well, could you tell me {', '.join(missing)}? "
            "For example: 'I want to become a Java Developer and learn SQL JOINs.'"
        )
    return {
        "detected_intent": phase7.get("detected_intent", "general_placement"),
        "detected_topic": topic,
        "needs_clarification": needs_clarification,
        "follow_up_question": follow_up,
        "explanation_style_used": explanation_style_for(state.get("profile")),
        "relevant_learning_plan_topic": relevant_plan_topic(topic, state.get("learning_plan")),
        "next_suggested_action": next_suggested_action(phase7.get("detected_intent", ""), topic),
    }


def route_after_assistant_clarity(state: AssistantState) -> str:
    return "ask_follow_up" if state.get("needs_clarification") else "prepare_prompt"


def ask_follow_up_assistant(state: AssistantState) -> dict:
    """Branch node: follow-up question becomes the response (no Gemini call)."""
    return {"response": state.get("follow_up_question", "")}


def prepare_assistant_prompt(state: AssistantState) -> dict:
    """Node 3: build the personalized prompt from retrieved context."""
    prompt = build_assistant_prompt(
        profile=state.get("profile"),
        learning_plan=state.get("learning_plan"),
        recent_messages=state.get("recent_messages", []),
        learning_preferences=state.get("learning_preferences"),
        memory=state.get("memory"),
        adaptive_context=state.get("adaptive_context", ""),
        message=state.get("user_message", ""),
        intent=state.get("detected_intent", ""),
        topic=state.get("detected_topic", ""),
        relevant_plan_topic_name=state.get("relevant_learning_plan_topic", ""),
    )
    return {"prompt": prompt}


def make_generate_assistant_answer_node(gemini_service: GeminiService):
    """Node 4: call Gemini and validate the reply before it can be saved/shown."""

    def generate_answer(state: AssistantState) -> dict:
        try:
            text = gemini_service.generate(state.get("prompt", ""))
            validated = validate_assistant_response(text)
        except GeminiNotConfigured:
            return {"response": "", "error": "gemini_not_configured"}
        except GeminiRequestError:
            return {"response": "", "error": "gemini_failed"}
        except InvalidAssistantResponse:
            return {"response": "", "error": "invalid_response"}
        return {"response": validated, "error": ""}

    return generate_answer


def route_after_generate(state: AssistantState) -> str:
    return "end" if state.get("error") else "persist_messages"


def make_persist_assistant_messages_node(messages_provider, sessions_provider):
    """Node 5: save the real user + assistant messages and touch the session."""

    def persist_messages(state: AssistantState) -> dict:
        try:
            sessions = sessions_provider()
            messages = messages_provider()
            ensure_session(
                sessions,
                state["user_id"],
                state["session_id"],
                state.get("detected_topic", ""),
                state.get("explanation_style_used", "simple"),
                # Phase 12 transparency: freeze the guidance actually used
                # this turn into the session snapshot (existing field).
                adaptive_guidance=(state.get("adaptive_recommendations") or {}).get("teaching_recommendations") or None,
            )
            save_message(messages, state["user_id"], state["session_id"], "user", state.get("user_message", ""))
            save_message(messages, state["user_id"], state["session_id"], "assistant", state.get("response", ""))
        except (DatabaseConnectionError, PyMongoError):
            return {"error": "database_unavailable"}
        return {"error": ""}

    return persist_messages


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


# ---------------------------------------------------------------------------
# Phase 10 practice nodes.
# Two small graphs share PracticeState:
#   generation:  load_context -> generate_and_save_questions
#   evaluation:  load_question -> evaluate_mcq | evaluate_short
#                -> save_assessment
# Providers are callables resolved at call time (production: MongoDB after
# lifespan; tests: fakes). Existing chat/plan/assistant graphs untouched.
# ---------------------------------------------------------------------------

from app.agent.state import PracticeState  # noqa: E402
from app.services.practice_service import (  # noqa: E402
    InvalidEvaluationOutput,
    InvalidGeneratedQuestions,
    InvalidSubmission,
    PracticeQuestionNotFound,
    build_evaluation_prompt,
    build_generation_prompt,
    evaluate_mcq,
    evaluate_short_result,
    find_question,
    parse_generated_questions,
    parse_short_evaluation,
    save_assessment,
    save_questions,
)
from app.services.adaptive_service import (  # noqa: E402
    build_assistant_context,
    build_recommendations_for_user,
    compute_recommendations,
    load_recent_assessments,
)
from app.services.memory_service import load_feedback_documents  # noqa: E402


def make_load_practice_context_node(
    profile_provider,
    plans_provider,
    assessments_provider=None,
    preferences_provider=None,
    memory_provider=None,
    feedback_provider=None,
):
    """Generation node 1: load REAL profile + latest plan when they exist.

    Both are optional context here (the topic/difficulty come from the
    request), so missing profile/plan is NOT an error — nothing invented.

    Phase 12: when the student chose difficulty="adaptive", the recent
    attempts/preferences/memory/feedback are loaded and the adaptive
    service resolves the difficulty (with its reason). Insufficient
    history falls back to Medium with an honest explanation — PrepMate
    never pretends to know ability it has not seen. Manual difficulty
    choices are always honoured as-is.
    """

    def load_context(state: PracticeState) -> dict:
        requested = state.get("difficulty", "medium")
        try:
            profile = profile_provider().find_one({"user_id": state["user_id"]})
            plan = get_latest_plan(plans_provider(), state["user_id"])
        except (DatabaseConnectionError, PyMongoError):
            return {
                "profile": None, "learning_plan": None, "error": "database_unavailable",
                "resolved_difficulty": "medium" if requested == "adaptive" else requested,
                "difficulty_selection": "adaptive" if requested == "adaptive" else "manual",
                "difficulty_reason": "", "adaptive_recommendations": None,
            }
        if requested != "adaptive":
            return {
                "profile": profile, "learning_plan": plan, "error": "",
                "resolved_difficulty": requested, "difficulty_selection": "manual",
                "difficulty_reason": "", "adaptive_recommendations": None,
            }
        try:
            recommendations = build_recommendations_for_user(
                preferences_provider() if preferences_provider else None,
                memory_provider() if memory_provider else None,
                assessments_provider() if assessments_provider else None,
                feedback_provider() if feedback_provider else None,
                state["user_id"],
            )
        except (DatabaseConnectionError, PyMongoError):
            return {
                "profile": profile, "learning_plan": plan, "error": "database_unavailable",
                "resolved_difficulty": "medium", "difficulty_selection": "adaptive",
                "difficulty_reason": "", "adaptive_recommendations": None,
            }
        if recommendations.get("sufficient_data") and recommendations.get("recommended_difficulty"):
            resolved, reason = recommendations["recommended_difficulty"], recommendations["difficulty_reason"]
        else:
            resolved, reason = "medium", recommendations.get("difficulty_reason", "")
        return {
            "profile": profile, "learning_plan": plan, "error": "",
            "resolved_difficulty": resolved, "difficulty_selection": "adaptive",
            "difficulty_reason": reason, "adaptive_recommendations": recommendations,
        }

    return load_context


def route_after_practice_context(state: PracticeState) -> str:
    return "end_with_error" if state.get("error") else "generate_and_save_questions"


def make_generate_and_save_practice_node(gemini_service, questions_provider):
    """Generation node 2: Gemini -> validated questions -> practice_questions."""

    def generate_and_save_questions(state: PracticeState) -> dict:
        # Phase 12: generate at the RESOLVED difficulty (manual choice or
        # adaptive recommendation); never at the literal string "adaptive".
        resolved = state.get("resolved_difficulty") or (
            "medium" if state.get("difficulty") == "adaptive" else state.get("difficulty", "medium")
        )
        prompt = build_generation_prompt(
            profile=state.get("profile"),
            learning_plan=state.get("learning_plan"),
            topic=state.get("topic", ""),
            difficulty=resolved,
            question_type=state.get("question_type", "mcq"),
            count=state.get("count", 3),
        )
        try:
            raw = gemini_service.generate(prompt)
            generated = parse_generated_questions(raw, state.get("question_type", "mcq"), state.get("count", 3))
        except GeminiNotConfigured:
            return {"questions": [], "error": "gemini_not_configured"}
        except GeminiRequestError:
            return {"questions": [], "error": "gemini_failed"}
        except InvalidGeneratedQuestions:
            return {"questions": [], "error": "invalid_ai_output"}
        try:
            documents = save_questions(
                questions_provider(),
                state["user_id"],
                state.get("topic", ""),
                resolved,
                state.get("question_type", "mcq"),
                generated,
                session_id=state.get("session_id") or None,
            )
        except (DatabaseConnectionError, PyMongoError):
            return {"questions": [], "error": "database_unavailable"}
        return {"questions": documents, "error": ""}

    return generate_and_save_questions


def make_load_practice_question_node(questions_provider):
    """Evaluation node 1: load the question strictly scoped to its owner."""

    def load_question(state: PracticeState) -> dict:
        try:
            question = find_question(questions_provider(), state["user_id"], state["question_id"])
        except PracticeQuestionNotFound:
            return {"question": None, "error": "question_not_found"}
        except (DatabaseConnectionError, PyMongoError):
            return {"question": None, "error": "database_unavailable"}
        return {"question": question, "error": ""}

    return load_question


def route_after_load_question(state: PracticeState) -> str:
    if state.get("error"):
        return "end_with_error"
    question = state.get("question") or {}
    return "evaluate_mcq" if question.get("question_type") == "mcq" else "evaluate_short"


def evaluate_mcq_node(state: PracticeState) -> dict:
    """Evaluation node (MCQ): deterministic marking, no Gemini call."""
    try:
        result = evaluate_mcq(state.get("question") or {}, state.get("answer", ""))
    except InvalidSubmission:
        return {"result": None, "error": "invalid_submission"}
    return {"result": result, "error": ""}


def make_evaluate_short_node(gemini_service):
    """Evaluation node (short answer): Gemini judgement, backend-forced marks."""

    def evaluate_short(state: PracticeState) -> dict:
        question = state.get("question") or {}
        prompt = build_evaluation_prompt(question, state.get("answer", ""))
        try:
            raw = gemini_service.generate(prompt)
            evaluation = parse_short_evaluation(raw)
        except GeminiNotConfigured:
            return {"result": None, "error": "gemini_not_configured"}
        except GeminiRequestError:
            return {"result": None, "error": "gemini_failed"}
        except InvalidEvaluationOutput:
            return {"result": None, "error": "invalid_ai_output"}
        return {"result": evaluate_short_result(question, evaluation), "error": ""}

    return evaluate_short


def route_after_practice_evaluation(state: PracticeState) -> str:
    return "end_with_error" if state.get("error") else "save_assessment"


def make_save_assessment_node(assessments_provider):
    """Evaluation node 3: persist the verified assessment exactly once."""

    def save_result(state: PracticeState) -> dict:
        try:
            document = save_assessment(
                assessments_provider(),
                state["user_id"],
                state.get("question") or {},
                state.get("answer", ""),
                state.get("result") or {},
            )
        except (DatabaseConnectionError, PyMongoError):
            return {"error": "database_unavailable"}
        result = dict(state.get("result") or {})
        result["saved_document"] = document
        return {"result": result, "error": ""}

    return save_result
