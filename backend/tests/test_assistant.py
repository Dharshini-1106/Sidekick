"""Phase 9 assistant tests — fake collections + stub Gemini, no real DB/key."""

import copy
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.agent.graph import build_assistant_graph
from app.api.routes.assistant import get_assistant_graph
from app.db.mongodb import DatabaseConnectionError
from app.main import app
from app.services.gemini_service import GeminiNotConfigured, GeminiRequestError

client = TestClient(app)

PROFILE = {
    "user_id": "test-user-001",
    "name": "Test Student",
    "target_role": "Java Developer",
    "programming_languages": ["Java"],
    "current_skills": ["HTML"],
    "difficult_topics": ["DSA", "SQL JOINs"],
    "preparation_goals": ["Crack product-based interviews"],
    "explanation_style": "step-by-step",
    "learning_method": "coding",
    "study_time_minutes": 90,
}

PLAN = {
    "user_id": "test-user-001",
    "plan_id": "plan-1",
    "title": "Java Developer Placement Plan",
    "target_role": "Java Developer",
    "duration_weeks": 8,
    "daily_study_minutes": 90,
    "status": "approved",
    "created_at": datetime(2026, 1, 1, tzinfo=timezone.utc),
    "phases": [
        {"phase_number": 1, "name": "Core Java", "weeks": "Week 1-3", "topics": ["OOP", "Collections"]},
        {"phase_number": 2, "name": "DSA and SQL", "weeks": "Week 4-8", "topics": ["DSA", "SQL JOINs"]},
    ],
}

STUB_ANSWER = "Step 1: JOINs combine rows. Example: SELECT ... FROM a JOIN b ..."


class FakeProfileCollection:
    def __init__(self, profiles=()):
        self.documents = {p["user_id"]: copy.deepcopy(p) for p in profiles}

    def find_one(self, query, sort=None):
        doc = self.documents.get(query["user_id"])
        return copy.deepcopy(doc) if doc else None


class RaisingProfileCollection:
    def find_one(self, query, sort=None):
        raise DatabaseConnectionError("fake db down")


class FakePlansCollection:
    def __init__(self, plans=()):
        self.documents = [copy.deepcopy(p) for p in plans]

    def find_one(self, query, sort=None):
        matches = [d for d in self.documents if d["user_id"] == query["user_id"]]
        if not matches:
            return None
        if sort:
            matches.sort(key=lambda d: d["created_at"], reverse=True)
        return copy.deepcopy(matches[0])


class FakeCursor:
    def __init__(self, docs):
        self._docs = list(docs)

    def sort(self, key, direction):
        self._docs.sort(key=lambda d: d.get(key), reverse=direction == -1)
        return self

    def limit(self, n):
        self._docs = self._docs[:n]
        return self

    def __iter__(self):
        return iter(self._docs)


class FakeMessagesCollection:
    def __init__(self):
        self.documents: list[dict] = []

    def insert_one(self, document):
        self.documents.append(copy.deepcopy(document))

    def find(self, query):
        matches = [
            d for d in self.documents
            if all(d.get(k) == v for k, v in query.items())
        ]
        return FakeCursor(matches)


class FakeSessionsCollection:
    def __init__(self):
        self.documents: list[dict] = []

    def insert_one(self, document):
        self.documents.append(copy.deepcopy(document))

    def find_one(self, query, sort=None):
        matches = [d for d in self.documents if all(d.get(k) == v for k, v in query.items())]
        if not matches:
            return None
        if sort:
            field, direction = sort[0]
            matches.sort(key=lambda d: d.get(field), reverse=direction == -1)
        return copy.deepcopy(matches[0])

    def update_one(self, query, update):
        for doc in self.documents:
            if all(doc.get(k) == v for k, v in query.items()):
                doc.update(update["$set"])
                return


class StubGemini:
    def __init__(self, text=STUB_ANSWER, error=None):
        self.text = text
        self.error = error
        self.prompts: list[str] = []

    def generate(self, prompt: str) -> str:
        self.prompts.append(prompt)
        if self.error is not None:
            raise self.error
        return self.text


@pytest.fixture
def assistant_env():
    env = {
        "profiles": FakeProfileCollection(profiles=[PROFILE]),
        "plans": FakePlansCollection(plans=[PLAN]),
        "messages": FakeMessagesCollection(),
        "sessions": FakeSessionsCollection(),
        "stub": StubGemini(),
    }
    graph = build_assistant_graph(
        gemini_service=env["stub"],
        profile_collection_provider=lambda: env["profiles"],
        plans_collection_provider=lambda: env["plans"],
        messages_collection_provider=lambda: env["messages"],
        sessions_collection_provider=lambda: env["sessions"],
    )
    app.dependency_overrides[get_assistant_graph] = lambda: graph
    yield env
    app.dependency_overrides.pop(get_assistant_graph, None)


def chat(message, user_id="test-user-001", session_id=None):
    payload = {"user_id": user_id, "message": message}
    if session_id:
        payload["session_id"] = session_id
    return client.post("/api/assistant/chat", json=payload)


# ------------------------------------------------------------- success path

def test_success_personalized_and_saved(assistant_env):
    response = chat("Explain SQL JOINs with an example")

    assert response.status_code == 200
    data = response.json()
    assert set(data) == {
        "session_id", "detected_intent", "detected_topic", "response",
        "explanation_style_used", "relevant_learning_plan_topic",
        "next_suggested_action",
    }
    assert data["session_id"]
    assert data["detected_intent"] == "learn_concept"
    assert data["detected_topic"] == "SQL JOINs"
    assert data["response"] == STUB_ANSWER
    assert data["explanation_style_used"] == "step-by-step"  # real profile style
    assert data["relevant_learning_plan_topic"] == "SQL JOINs"  # from real plan
    assert "SQL JOINs" in data["next_suggested_action"]

    prompt = assistant_env["stub"].prompts[0]
    assert "Java Developer" in prompt and "90 minutes" in prompt
    assert "step-by-step" in prompt and "SQL JOINs" in prompt

    saved = assistant_env["messages"].documents
    assert [(m["role"], m["user_id"], m["session_id"]) for m in saved] == [
        ("user", "test-user-001", data["session_id"]),
        ("assistant", "test-user-001", data["session_id"]),
    ]
    assert saved[0]["content"] == "Explain SQL JOINs with an example"
    assert saved[1]["content"] == STUB_ANSWER

    sessions = assistant_env["sessions"].documents
    assert len(sessions) == 1
    assert sessions[0]["session_number"] == 1
    assert sessions[0]["topics_covered"] == ["SQL JOINs"]


def test_missing_profile_and_plan_still_works(assistant_env):
    response = chat("Explain SQL JOINs with an example", user_id="ghost-user")

    assert response.status_code == 200
    data = response.json()
    assert data["explanation_style_used"] == "simple"  # default, not invented
    assert data["relevant_learning_plan_topic"] == ""
    prompt = assistant_env["stub"].prompts[0]
    assert "No saved student profile is available" in prompt
    assert "No saved learning plan is available" in prompt
    assert len(assistant_env["messages"].documents) == 2  # turn still saved


# ------------------------------------------------------------------- history

def test_history_same_session_loaded_and_isolated(assistant_env):
    first = chat("Explain SQL JOINs with an example", session_id="s1").json()
    assert first["session_id"] == "s1"

    # Seed another session + another user's message: must never leak in.
    assistant_env["messages"].insert_one(
        {"user_id": "test-user-001", "session_id": "other", "role": "user",
         "content": "SECRET-OTHER-SESSION", "created_at": datetime.now(timezone.utc)}
    )
    assistant_env["messages"].insert_one(
        {"user_id": "someone-else", "session_id": "s1", "role": "user",
         "content": "SECRET-OTHER-USER", "created_at": datetime.now(timezone.utc)}
    )

    chat("Now explain DSA arrays briefly", session_id="s1")
    prompt = assistant_env["stub"].prompts[-1]
    assert "Explain SQL JOINs with an example" in prompt  # same-session history
    assert STUB_ANSWER in prompt
    assert "SECRET-OTHER-SESSION" not in prompt
    assert "SECRET-OTHER-USER" not in prompt
    # Same session reused, not duplicated:
    assert len([s for s in assistant_env["sessions"].documents if s["session_id"] == "s1"]) == 1


# ------------------------------------------------------------------ follow-up

def test_unclear_question_asks_follow_up_without_gemini(assistant_env):
    response = chat("Help me")

    assert response.status_code == 200
    assert "could you tell me" in response.json()["response"].lower()
    assert assistant_env["stub"].prompts == []  # Gemini never called
    # The follow-up turn is still saved as a real conversation turn:
    assert [m["role"] for m in assistant_env["messages"].documents] == ["user", "assistant"]


# --------------------------------------------------------------------- errors

def test_gemini_not_configured_returns_503_and_saves_nothing(assistant_env):
    assistant_env["stub"].error = GeminiNotConfigured("no key")

    assert chat("Explain SQL JOINs with an example").status_code == 503
    assert assistant_env["messages"].documents == []
    assert assistant_env["sessions"].documents == []


def test_gemini_failure_returns_generic_502_and_saves_nothing(assistant_env):
    assistant_env["stub"].error = GeminiRequestError("provider exploded internally")

    response = chat("Explain SQL JOINs with an example")
    assert response.status_code == 502
    assert "provider exploded" not in response.text
    assert assistant_env["messages"].documents == []


def test_empty_ai_response_returns_502_and_saves_nothing(assistant_env):
    assistant_env["stub"].text = "   "

    assert chat("Explain SQL JOINs with an example").status_code == 502
    assert assistant_env["messages"].documents == []


def test_database_error_returns_503(assistant_env):
    graph = build_assistant_graph(
        gemini_service=assistant_env["stub"],
        profile_collection_provider=lambda: RaisingProfileCollection(),
        plans_collection_provider=lambda: assistant_env["plans"],
        messages_collection_provider=lambda: assistant_env["messages"],
        sessions_collection_provider=lambda: assistant_env["sessions"],
    )
    app.dependency_overrides[get_assistant_graph] = lambda: graph
    try:
        assert chat("Explain SQL JOINs with an example").status_code == 503
    finally:
        app.dependency_overrides.pop(get_assistant_graph, None)
    assert assistant_env["stub"].prompts == []


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"user_id": "test-user-001"},  # missing message
        {"user_id": "test-user-001", "message": "   "},  # blank message
        {"user_id": "   ", "message": "hi"},  # blank user_id
        {"user_id": "test-user-001", "message": "x" * 2001},  # too long
    ],
)
def test_validation_returns_422(assistant_env, payload):
    assert client.post("/api/assistant/chat", json=payload).status_code == 422
    assert assistant_env["stub"].prompts == []
