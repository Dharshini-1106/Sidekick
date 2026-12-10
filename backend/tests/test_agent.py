"""Phase 7 LangGraph + agent endpoint tests — stub Gemini, no key/network.

The graph accepts any object with a `generate(prompt) -> str` method, so
tests inject a recording stub instead of the real GeminiService.
"""

import pytest
from fastapi.testclient import TestClient

from app.agent.graph import build_graph
from app.agent.nodes import route_after_clarity, understand_request
from app.agent.state import initial_state
from app.main import app
from app.api.routes.agent import get_agent_graph
from app.services.gemini_service import GeminiNotConfigured, GeminiRequestError

client = TestClient(app)

CLEAR_MESSAGE = "I want to prepare for a Java Developer role. Explain Java loops in simple words."
UNCLEAR_MESSAGE = "Help me prepare for placement."


class StubGemini:
    """Recording stand-in for GeminiService."""

    def __init__(self, text="Loops repeat steps. Example: print 3 stars.", error=None):
        self.text = text
        self.error = error
        self.prompts: list[str] = []

    def generate(self, prompt: str) -> str:
        self.prompts.append(prompt)
        if self.error is not None:
            raise self.error
        return self.text


def run_graph(message, stub):
    graph = build_graph(stub)
    return graph.invoke(initial_state("test-user", message))


# --------------------------------------------------------- graph structure

def test_graph_initialization_has_all_nodes():
    graph = build_graph(StubGemini())

    node_names = set(graph.get_graph().nodes.keys())
    assert {"understand_request", "check_clarity", "ask_follow_up", "generate_response"} <= node_names


def test_route_after_clarity_branches():
    assert route_after_clarity({"needs_clarification": True}) == "ask_follow_up"
    assert route_after_clarity({"needs_clarification": False}) == "generate_response"


# ------------------------------------------------------------ clear request

def test_clear_request_generates_response():
    stub = StubGemini()
    result = run_graph(CLEAR_MESSAGE, stub)

    assert result["needs_clarification"] is False
    assert result["follow_up_question"] == ""
    assert result["detected_intent"] == "learn_concept"
    assert "Java Developer" in result["student_goal"]
    assert result["response"] == stub.text
    assert result["next_action"] == "responded"
    assert result["error"] == ""
    # Gemini was called once, with the student message inside the prompt.
    assert len(stub.prompts) == 1
    assert "Java loops" in stub.prompts[0]


def test_understand_request_detects_intent_and_topic():
    update = understand_request(initial_state("u1", "Give me practice questions for SQL"))

    assert update["detected_intent"] == "practice"
    assert "SQL" in update["student_goal"]
    assert update["missing_information"] == []


# ---------------------------------------------------------- unclear request

def test_unclear_request_asks_follow_up_without_calling_gemini():
    stub = StubGemini()
    result = run_graph(UNCLEAR_MESSAGE, stub)

    assert result["needs_clarification"] is True
    assert result["missing_information"]  # something was identified as missing
    assert "could you tell me" in result["follow_up_question"].lower()
    assert result["response"] == result["follow_up_question"]
    assert result["next_action"] == "ask_follow_up"
    assert stub.prompts == []  # Gemini was NOT called for an unclear request


def test_plan_request_without_goal_asks_follow_up():
    result = run_graph("Make a study plan for me", StubGemini())

    assert result["detected_intent"] == "learning_plan"
    assert result["needs_clarification"] is True


# -------------------------------------------------------------- Gemini errors

def test_gemini_not_configured_is_controlled_state():
    stub = StubGemini(error=GeminiNotConfigured("no key"))
    result = run_graph(CLEAR_MESSAGE, stub)

    assert result["error"] == "gemini_not_configured"
    assert result["response"] == ""
    assert result["next_action"] == "service_unavailable"


def test_gemini_failure_is_controlled_state():
    stub = StubGemini(error=GeminiRequestError("provider down"))
    result = run_graph(CLEAR_MESSAGE, stub)

    assert result["error"] == "gemini_failed"
    assert result["response"] == ""
    assert result["next_action"] == "service_unavailable"


# ---------------------------------------------------------------- API tests

@pytest.fixture
def stub_graph():
    state = {"stub": StubGemini()}
    app.dependency_overrides[get_agent_graph] = lambda: build_graph(state["stub"])
    yield state
    app.dependency_overrides.pop(get_agent_graph, None)


def test_api_clear_request_response_structure(stub_graph):
    response = client.post(
        "/api/agent/chat",
        json={"user_id": "test-user", "message": CLEAR_MESSAGE},
    )

    assert response.status_code == 200
    data = response.json()
    assert set(data.keys()) == {
        "detected_intent",
        "student_goal",
        "needs_clarification",
        "follow_up_question",
        "response",
        "next_action",
    }
    assert data["needs_clarification"] is False
    assert data["next_action"] == "responded"
    assert data["response"] == stub_graph["stub"].text


def test_api_unclear_request_returns_follow_up(stub_graph):
    response = client.post(
        "/api/agent/chat",
        json={"user_id": "test-user", "message": UNCLEAR_MESSAGE},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["needs_clarification"] is True
    assert data["follow_up_question"]
    assert data["response"] == data["follow_up_question"]
    assert stub_graph["stub"].prompts == []


def test_api_gemini_not_configured_returns_clean_503(stub_graph):
    stub_graph["stub"] = StubGemini(error=GeminiNotConfigured("no key"))

    response = client.post(
        "/api/agent/chat",
        json={"user_id": "test-user", "message": CLEAR_MESSAGE},
    )

    assert response.status_code == 503
    assert "GEMINI_API_KEY" in response.json()["detail"]


def test_api_gemini_failure_returns_clean_502(stub_graph):
    stub_graph["stub"] = StubGemini(error=GeminiRequestError("provider down"))

    response = client.post(
        "/api/agent/chat",
        json={"user_id": "test-user", "message": CLEAR_MESSAGE},
    )

    assert response.status_code == 502
    assert "provider down" not in response.text


@pytest.mark.parametrize(
    "payload",
    [
        {"user_id": "test-user", "message": ""},
        {"user_id": "test-user", "message": "   "},
        {"user_id": "test-user"},  # missing message
        {"message": "hello"},  # missing user_id
        {"user_id": "test-user", "message": "x" * 2001},  # too long
    ],
)
def test_api_invalid_input_returns_422(stub_graph, payload):
    response = client.post("/api/agent/chat", json=payload)

    assert response.status_code == 422
