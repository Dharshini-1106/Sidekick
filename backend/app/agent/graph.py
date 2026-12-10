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
    make_generate_response_node,
    route_after_clarity,
    understand_request,
)
from app.agent.state import AgentState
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
