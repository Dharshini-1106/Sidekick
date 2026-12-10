"""LangGraph workflow assembly (Phase 7).

Workflow:

    START -> understand_request -> check_clarity
                                        |
                        (conditional edge: route_after_clarity)
                        |                              |
                  ask_follow_up                generate_response
                        |                              |
                        +--------------> END <---------+

`build_graph(gemini_service=...)` compiles a fresh graph around any
Gemini-like service, which is how tests inject a stub. The module-level
`agent_graph` is the production graph (no client is created by merely
building it — GeminiService connects lazily on first generate call).
Future phases can add nodes (profile retrieval, planning, practice,
memory...) without changing this shape.
"""

from langgraph.graph import END, START, StateGraph

from app.agent.nodes import (
    ask_follow_up,
    ask_follow_up_assistant,
    check_clarity,
    evaluate_mcq_node,
    make_evaluate_short_node,
    make_generate_and_save_practice_node,
    make_generate_and_save_plan_node,
    make_generate_assistant_answer_node,
    make_generate_response_node,
    make_load_practice_context_node,
    make_load_practice_question_node,
    make_persist_assistant_messages_node,
    make_retrieve_assistant_context_node,
    make_retrieve_profile_node,
    make_save_assessment_node,
    prepare_assistant_prompt,
    route_after_assistant_clarity,
    route_after_clarity,
    route_after_generate,
    route_after_load_question,
    route_after_practice_context,
    route_after_practice_evaluation,
    route_after_retrieve_profile,
    understand_assistant_question,
    understand_request,
)
from app.agent.state import AgentState, AssistantState, LearningPlanState, PracticeState
from app.services.gemini_service import GeminiService


def build_graph(gemini_service: GeminiService | None = None):
    """Compile the Phase 7 graph around the given Gemini service."""
    service = gemini_service or GeminiService()

    builder = StateGraph(AgentState)
    builder.add_node("understand_request", understand_request)
    builder.add_node("check_clarity", check_clarity)
    builder.add_node("ask_follow_up", ask_follow_up)
    builder.add_node("generate_response", make_generate_response_node(service))

    builder.add_edge(START, "understand_request")
    builder.add_edge("understand_request", "check_clarity")
    builder.add_conditional_edges(
        "check_clarity",
        route_after_clarity,
        {
            "ask_follow_up": "ask_follow_up",
            "generate_response": "generate_response",
        },
    )
    builder.add_edge("ask_follow_up", END)
    builder.add_edge("generate_response", END)

    return builder.compile()


# Production graph, built once at import (compiling only wires nodes;
# it does not call Gemini or connect to anything external).
agent_graph = build_graph()


def _default_profile_collection():
    from app.db.mongodb import mongo_manager

    return mongo_manager.get_database()["student_profiles"]


def _default_plans_collection():
    from app.db.mongodb import mongo_manager

    return mongo_manager.get_database()["learning_plans"]


def build_learning_plan_graph(
    gemini_service=None,
    profile_collection_provider=None,
    plans_collection_provider=None,
):
    """Compile the Phase 8 plan subgraph around injected dependencies.

    Flow: START -> retrieve_profile -> (found) generate_and_save_plan -> END
                                 -----> END (error state, e.g. no profile)
    Providers are callables resolved at call time, so production reads
    MongoDB after lifespan startup and tests inject fake collections.
    """
    service = gemini_service or GeminiService()
    builder = StateGraph(LearningPlanState)
    builder.add_node(
        "retrieve_profile",
        make_retrieve_profile_node(profile_collection_provider or _default_profile_collection),
    )
    builder.add_node(
        "generate_and_save_plan",
        make_generate_and_save_plan_node(
            service,
            profile_collection_provider or _default_profile_collection,
            plans_collection_provider or _default_plans_collection,
        ),
    )
    builder.add_edge(START, "retrieve_profile")
    builder.add_conditional_edges(
        "retrieve_profile",
        route_after_retrieve_profile,
        {
            "generate_and_save_plan": "generate_and_save_plan",
            "end_with_error": END,
        },
    )
    builder.add_edge("generate_and_save_plan", END)
    return builder.compile()


def _default_messages_collection():
    from app.db.mongodb import mongo_manager

    return mongo_manager.get_database()["messages"]


def _default_sessions_collection():
    from app.db.mongodb import mongo_manager

    return mongo_manager.get_database()["learning_sessions"]


def _default_preferences_collection():
    from app.db.mongodb import mongo_manager

    return mongo_manager.get_database()["learning_preferences"]


def _default_memory_collection():
    from app.db.mongodb import mongo_manager

    return mongo_manager.get_database()["long_term_memory"]


def _route_after_retrieve_context(state: AssistantState) -> str:
    return "end_with_error" if state.get("error") else "understand_question"


def build_assistant_graph(
    gemini_service=None,
    profile_collection_provider=None,
    plans_collection_provider=None,
    messages_collection_provider=None,
    sessions_collection_provider=None,
    preferences_collection_provider=None,
    memory_collection_provider=None,
    assessments_collection_provider=None,
    feedback_collection_provider=None,
):
    """Compile the Phase 9 assistant subgraph around injected dependencies.

    Flow: START -> retrieve_context -> understand_question
              -> (clarify) ask_follow_up -> persist_messages -> END
              -> (clear) prepare_prompt -> generate_answer
              -> persist_messages (only on success) -> END
    Providers are callables resolved at call time, so production reads
    MongoDB after lifespan startup and tests inject fake collections.
    """
    service = gemini_service or GeminiService()
    profile_provider = profile_collection_provider or _default_profile_collection
    plans_provider = plans_collection_provider or _default_plans_collection
    messages_provider = messages_collection_provider or _default_messages_collection
    sessions_provider = sessions_collection_provider or _default_sessions_collection
    # Phase 11: preferences/memory are optional context (loaded in a
    # failure-swallowing branch of the retrieve node), so real-collection
    # defaults are safe even where no memory exists yet.
    preferences_provider = preferences_collection_provider or _default_preferences_collection
    memory_provider = memory_collection_provider or _default_memory_collection
    # Phase 12: attempts/feedback feed the optional adaptive-context branch.
    assessments_provider = assessments_collection_provider or _default_assessments_collection
    feedback_provider = feedback_collection_provider or _default_feedback_collection

    builder = StateGraph(AssistantState)
    builder.add_node(
        "retrieve_context",
        make_retrieve_assistant_context_node(
            profile_provider, plans_provider, messages_provider, preferences_provider, memory_provider,
            assessments_provider=assessments_provider, feedback_provider=feedback_provider,
        ),
    )
    builder.add_node("understand_question", understand_assistant_question)
    builder.add_node("ask_follow_up", ask_follow_up_assistant)
    builder.add_node("prepare_prompt", prepare_assistant_prompt)
    builder.add_node("generate_answer", make_generate_assistant_answer_node(service))
    builder.add_node(
        "persist_messages",
        make_persist_assistant_messages_node(messages_provider, sessions_provider),
    )

    builder.add_edge(START, "retrieve_context")
    builder.add_conditional_edges(
        "retrieve_context",
        _route_after_retrieve_context,
        {"understand_question": "understand_question", "end_with_error": END},
    )
    builder.add_conditional_edges(
        "understand_question",
        route_after_assistant_clarity,
        {"ask_follow_up": "ask_follow_up", "prepare_prompt": "prepare_prompt"},
    )
    builder.add_edge("ask_follow_up", "persist_messages")
    builder.add_edge("prepare_prompt", "generate_answer")
    builder.add_conditional_edges(
        "generate_answer",
        route_after_generate,
        {"persist_messages": "persist_messages", "end": END},
    )
    builder.add_edge("persist_messages", END)
    return builder.compile()


def _default_questions_collection():
    from app.db.mongodb import mongo_manager

    return mongo_manager.get_database()["practice_questions"]


def _default_assessments_collection():
    from app.db.mongodb import mongo_manager

    return mongo_manager.get_database()["assessment_results"]


def _default_feedback_collection():
    from app.db.mongodb import mongo_manager

    return mongo_manager.get_database()["feedback"]


def build_practice_generation_graph(
    gemini_service=None,
    profile_collection_provider=None,
    plans_collection_provider=None,
    questions_collection_provider=None,
    assessments_collection_provider=None,
    preferences_collection_provider=None,
    memory_collection_provider=None,
    feedback_collection_provider=None,
):
    """Compile the Phase 10 question-generation subgraph.

    Flow: START -> load_context -> generate_and_save_questions -> END
    (context loads are optional; errors end via the error state).
    Phase 12: load_context also resolves difficulty="adaptive" from the
    student's real attempts/feedback (manual choices always win).
    """
    service = gemini_service or GeminiService()
    builder = StateGraph(PracticeState)
    builder.add_node(
        "load_context",
        make_load_practice_context_node(
            profile_collection_provider or _default_profile_collection,
            plans_collection_provider or _default_plans_collection,
            assessments_collection_provider or _default_assessments_collection,
            preferences_collection_provider or _default_preferences_collection,
            memory_collection_provider or _default_memory_collection,
            feedback_collection_provider or _default_feedback_collection,
        ),
    )
    builder.add_node(
        "generate_and_save_questions",
        make_generate_and_save_practice_node(
            service, questions_collection_provider or _default_questions_collection
        ),
    )
    builder.add_edge(START, "load_context")
    builder.add_conditional_edges(
        "load_context",
        route_after_practice_context,
        {"generate_and_save_questions": "generate_and_save_questions", "end_with_error": END},
    )
    builder.add_edge("generate_and_save_questions", END)
    return builder.compile()


def build_practice_evaluation_graph(
    gemini_service=None,
    questions_collection_provider=None,
    assessments_collection_provider=None,
):
    """Compile the Phase 10 answer-evaluation subgraph.

    Flow: START -> load_question -> evaluate_mcq (deterministic, no Gemini)
                                -> evaluate_short (Gemini judgement)
             -> save_assessment -> END   (any node error -> END, nothing saved)
    """
    service = gemini_service or GeminiService()
    builder = StateGraph(PracticeState)
    builder.add_node(
        "load_question",
        make_load_practice_question_node(questions_collection_provider or _default_questions_collection),
    )
    builder.add_node("evaluate_mcq", evaluate_mcq_node)
    builder.add_node("evaluate_short", make_evaluate_short_node(service))
    builder.add_node(
        "save_assessment",
        make_save_assessment_node(assessments_collection_provider or _default_assessments_collection),
    )
    builder.add_edge(START, "load_question")
    builder.add_conditional_edges(
        "load_question",
        route_after_load_question,
        {
            "evaluate_mcq": "evaluate_mcq",
            "evaluate_short": "evaluate_short",
            "end_with_error": END,
        },
    )
    builder.add_conditional_edges(
        "evaluate_mcq",
        route_after_practice_evaluation,
        {"save_assessment": "save_assessment", "end_with_error": END},
    )
    builder.add_conditional_edges(
        "evaluate_short",
        route_after_practice_evaluation,
        {"save_assessment": "save_assessment", "end_with_error": END},
    )
    builder.add_edge("save_assessment", END)
    return builder.compile()
