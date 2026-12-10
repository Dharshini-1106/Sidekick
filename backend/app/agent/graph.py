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
    check_clarity,
    make_generate_and_save_plan_node,
    make_generate_response_node,
    make_retrieve_profile_node,
    route_after_clarity,
    route_after_retrieve_profile,
    understand_request,
)
from app.agent.state import AgentState, LearningPlanState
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
                                 \-----> END (error state, e.g. no profile)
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
