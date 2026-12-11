"""Phase 11 feedback + memory tests — fake collections + stub AI provider."""

import copy
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.agent.graph import build_assistant_graph
from app.api.routes.assistant import get_assistant_graph
from app.api.routes.feedback import (
    get_feedback_collection,
    get_learning_preferences_collection,
    get_long_term_memory_collection,
)
from app.db.mongodb import DatabaseConnectionError
from app.main import app
from app.services.openrouter_service import OpenRouterRequestError

client = TestClient(app)

USER = "test-user-001"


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


class FakeFeedbackCollection:
    def __init__(self):
        self.documents: list[dict] = []

    def insert_one(self, document):
        self.documents.append(copy.deepcopy(document))

    def find(self, query):
        matches = [d for d in self.documents if all(d.get(k) == v for k, v in query.items())]
        return FakeCursor(matches)


class RaisingFeedbackCollection:
    def insert_one(self, document):
        raise DatabaseConnectionError("fake db down")

    def find(self, query):
        raise DatabaseConnectionError("fake db down")


class FakeSingleUserCollection:
    """learning_preferences / long_term_memory: one doc per user."""

    def __init__(self):
        self.documents: list[dict] = []

    def find_one(self, query, sort=None):
        for doc in self.documents:
            if all(doc.get(k) == v for k, v in query.items()):
                return copy.deepcopy(doc)
        return None

    def insert_one(self, document):
        self.documents.append(copy.deepcopy(document))

    def update_one(self, query, update):
        for doc in self.documents:
            if all(doc.get(k) == v for k, v in query.items()):
                doc.update(update["$set"])
                return


class FakeProfileCollection:
    def __init__(self, profiles=()):
        self.documents = {p["user_id"]: copy.deepcopy(p) for p in profiles}

    def find_one(self, query, sort=None):
        doc = self.documents.get(query["user_id"])
        return copy.deepcopy(doc) if doc else None


class FakePlansCollection:
    def find_one(self, query, sort=None):
        return None


class FakeMessagesCollection:
    def __init__(self):
        self.documents: list[dict] = []

    def insert_one(self, document):
        self.documents.append(copy.deepcopy(document))

    def find(self, query):
        matches = [d for d in self.documents if all(d.get(k) == v for k, v in query.items())]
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


class NullCollection:
    def find_one(self, query, sort=None):
        return None


class StubAI:
    def __init__(self, text="Simple answer about the topic."):
        self.text = text
        self.error = None
        self.prompts: list[str] = []

    def generate(self, prompt: str) -> str:
        self.prompts.append(prompt)
        if self.error is not None:
            raise self.error
        return self.text


@pytest.fixture
def memory_env():
    env = {
        "feedback": FakeFeedbackCollection(),
        "preferences": FakeSingleUserCollection(),
        "memory": FakeSingleUserCollection(),
    }
    app.dependency_overrides[get_feedback_collection] = lambda: env["feedback"]
    app.dependency_overrides[get_learning_preferences_collection] = lambda: env["preferences"]
    app.dependency_overrides[get_long_term_memory_collection] = lambda: env["memory"]
    yield env
    for dep in (get_feedback_collection, get_learning_preferences_collection, get_long_term_memory_collection):
        app.dependency_overrides.pop(dep, None)


def submit_feedback(env, category="explanation", rating=4, comment="", topic="", user_id=USER, **extra):
    payload = {"user_id": user_id, "category": category, "rating": rating,
               "comment": comment, "topic": topic}
    payload.update(extra)
    return client.post("/api/feedback", json=payload)


def get_memory(user_id=USER):
    return client.get(f"/api/memory/{user_id}").json()


# ------------------------------------------------------------- submission

def test_submit_valid_feedback_saved_and_returned(memory_env):
    response = submit_feedback(memory_env, rating=4, comment="Clear intro.", topic="SQL")

    assert response.status_code == 201
    data = response.json()
    assert data["feedback_id"] and "_id" not in data
    assert data["category"] == "explanation" and data["rating"] == 4
    assert data["topic"] == "SQL" and data["created_at"]
    saved = memory_env["feedback"].documents
    assert len(saved) == 1 and saved[0]["likes_simple_examples"] is False


@pytest.mark.parametrize(
    "payload",
    [
        {"user_id": USER, "category": "explanation", "rating": 0},
        {"user_id": USER, "category": "explanation", "rating": 6},
        {"user_id": USER, "category": "explanation"},  # missing rating
        {"user_id": USER, "rating": 4},  # missing category
        {"user_id": "   ", "category": "explanation", "rating": 4},
        {"user_id": USER, "category": "unknown_thing", "rating": 4},
    ],
)
def test_submit_invalid_feedback_422(memory_env, payload):
    assert client.post("/api/feedback", json=payload).status_code == 422
    assert memory_env["feedback"].documents == []


def test_feedback_retrieval_newest_first_with_limit(memory_env):
    submit_feedback(memory_env, comment="first")
    submit_feedback(memory_env, comment="second")
    submit_feedback(memory_env, comment="third")

    data = client.get(f"/api/feedback/{USER}").json()
    assert data["count"] == 3
    assert [f["comment"] for f in data["feedback"]] == ["third", "second", "first"]

    limited = client.get(f"/api/feedback/{USER}?limit=2").json()
    assert limited["count"] == 2
    assert client.get(f"/api/feedback/{USER}?limit=0").status_code == 422


# ------------------------------------------------------- preference rules

def test_preference_confirmed_after_two_supporting_signals(memory_env):
    for _ in range(2):
        submit_feedback(memory_env, rating=2, comment="Too complicated, please explain in simple words.", topic="SQL")

    memory = get_memory()
    assert memory["has_memory"] is True
    assert "Prefers simple explanations" in memory["confirmed_preferences"]
    assert "SQL" in memory["difficult_topics"]  # two low-rating topic signals

    prefs = memory_env["preferences"].documents[0]
    assert prefs["prefers_simple_explanations"] is True
    assert prefs["evidence"]["simple"]["support"] == 2
    assert len(prefs["evidence"]["simple"]["feedback_ids"]) == 2  # source preserved


def test_ambiguous_feedback_confirms_nothing(memory_env):
    submit_feedback(memory_env, rating=3, comment="It was okay.", topic="Java")
    submit_feedback(memory_env, rating=1, comment="bad", topic="Java")  # single low rating

    memory = get_memory()
    assert memory["confirmed_preferences"] == []
    assert memory["difficult_topics"] == []  # only ONE Java-difficulty signal
    prefs = memory_env["preferences"].documents[0]
    assert prefs["prefers_simple_explanations"] is False
    assert prefs["evidence"]["simple"]["support"] == 0  # low rating alone != signal


def test_contradictory_feedback_updates_preference(memory_env):
    for _ in range(2):
        submit_feedback(memory_env, rating=2, comment="Too complicated, explain simply.")
    assert "Prefers simple explanations" in get_memory()["confirmed_preferences"]

    for _ in range(2):
        submit_feedback(memory_env, rating=5, comment="Please give a detailed explanation, this is too short.")

    prefs = memory_env["preferences"].documents[0]
    assert prefs["prefers_simple_explanations"] is False  # support 2 vs oppose 2
    assert prefs["prefers_shorter_explanations"] is False
    assert "Prefers simple explanations" not in get_memory()["confirmed_preferences"]


def test_more_practice_from_checkbox_and_comment(memory_env):
    submit_feedback(memory_env, category="overall_experience", rating=5,
                    wants_more_practice=True)
    submit_feedback(memory_env, rating=4, comment="Give me more practice questions please.")
    assert "Wants more practice questions" in get_memory()["confirmed_preferences"]


def test_practice_difficulty_observations_recorded(memory_env):
    submit_feedback(memory_env, category="practice_difficulty", rating=2,
                    difficulty_note="too_hard", topic="DSA")
    submit_feedback(memory_env, category="practice_difficulty", rating=2,
                    difficulty_note="too_hard", topic="DSA")

    prefs = memory_env["preferences"].documents[0]
    assert prefs["practice_difficulty_observations"]["too_hard"] == 2
    assert "too_hard ×2" in get_memory()["summary"]


# ------------------------------------------------------------------- memory

def test_memory_empty_before_any_feedback(memory_env):
    assert get_memory("ghost") == {
        "user_id": "ghost", "has_memory": False, "summary": "",
        "confirmed_preferences": [], "difficult_topics": [], "observations": [],
        "feedback_count": 0, "last_feedback_at": None, "updated_at": None,
    }


def test_memory_shape_and_no_mongo_id(memory_env):
    submit_feedback(memory_env, rating=2, comment="Too complicated.", topic="SQL")
    data = get_memory()
    assert data["has_memory"] is True
    assert data["feedback_count"] == 1
    assert data["summary"].startswith("Based on 1 feedback entry")
    assert data["updated_at"] and data["last_feedback_at"]
    assert "_id" not in data


def test_refresh_never_duplicates_memory_or_preferences(memory_env):
    submit_feedback(memory_env, rating=4, comment="Good examples help a lot.")
    submit_feedback(memory_env, rating=4, comment="More practical examples help me.")

    for _ in range(2):
        response = client.post(f"/api/memory/{USER}/refresh")
        assert response.status_code == 200

    assert len(memory_env["memory"].documents) == 1
    assert len(memory_env["preferences"].documents) == 1
    assert response.json()["feedback_count"] == 2
    assert "Needs more practical examples" in response.json()["confirmed_preferences"]


def test_refresh_builds_from_directly_stored_feedback(memory_env):
    now = datetime.now(timezone.utc)
    memory_env["feedback"].documents.append({
        "user_id": USER, "feedback_id": "seeded-1", "session_id": None,
        "category": "explanation", "rating": 2,
        "comment": "Too complicated, explain simply step by step.",
        "likes_simple_examples": True, "topic": "Python",
        "difficulty_note": None, "wants_more_practice": None, "created_at": now,
    })
    memory_env["feedback"].documents.append({
        "user_id": USER, "feedback_id": "seeded-2", "session_id": None,
        "category": "explanation", "rating": 2,
        "comment": "Simpler words please, one step at a time.",
        "likes_simple_examples": True, "topic": "Python",
        "difficulty_note": None, "wants_more_practice": None, "created_at": now,
    })

    data = client.post(f"/api/memory/{USER}/refresh").json()
    assert "Prefers simple explanations" in data["confirmed_preferences"]
    assert "Prefers step-by-step teaching" in data["confirmed_preferences"]
    assert data["difficult_topics"] == ["Python"]


def test_memory_isolation_between_users(memory_env):
    submit_feedback(memory_env, rating=2, comment="Too complicated, explain simply.")
    submit_feedback(memory_env, rating=2, comment="Explain in simple words.")

    other_feedback = client.get("/api/feedback/other-user").json()
    assert other_feedback["count"] == 0
    assert get_memory("other-user")["has_memory"] is False

    client.post("/api/memory/other-user/refresh")
    assert get_memory("other-user")["feedback_count"] == 0
    assert get_memory()["feedback_count"] == 2  # A untouched by B's refresh


def test_database_failure_returns_503(memory_env):
    app.dependency_overrides[get_feedback_collection] = lambda: RaisingFeedbackCollection()
    try:
        assert submit_feedback(memory_env).status_code == 503
        assert client.post(f"/api/memory/{USER}/refresh").status_code == 503
    finally:
        app.dependency_overrides.pop(get_feedback_collection, None)


# --------------------------------------------------------- assistant context

PROFILE = {
    "user_id": USER, "target_role": "Java Developer",
    "programming_languages": ["Java"], "current_skills": ["HTML"],
    "difficult_topics": [], "preparation_goals": [],
    "explanation_style": "simple", "learning_method": "examples",
    "study_time_minutes": 60,
}


def _assistant_graph(env, prefs_provider, memory_provider):
    profiles = FakeProfileCollection(profiles=[PROFILE])
    messages = FakeMessagesCollection()
    sessions = FakeSessionsCollection()
    stub = env.setdefault("stub", StubAI())
    return build_assistant_graph(
        ai_service=stub,
        profile_collection_provider=lambda: profiles,
        plans_collection_provider=lambda: FakePlansCollection(),
        messages_collection_provider=lambda: messages,
        sessions_collection_provider=lambda: sessions,
        preferences_collection_provider=prefs_provider,
        memory_collection_provider=memory_provider,
    )


def test_assistant_prompt_includes_saved_memory(memory_env):
    env = memory_env
    prefs = FakeSingleUserCollection()
    prefs.insert_one({
        "user_id": USER, "prefers_simple_explanations": True,
        "difficult_topics_from_feedback": ["SQL"],
    })
    memory_docs = FakeSingleUserCollection()
    memory_docs.insert_one({
        "user_id": USER,
        "summary": "Based on 4 feedback entries from this student, they prefer: Prefers simple explanations.",
        "confirmed_preferences": ["Prefers simple explanations"],
        "difficult_topics": ["SQL"],
    })
    graph = _assistant_graph(env, lambda: prefs, lambda: memory_docs)
    app.dependency_overrides[get_assistant_graph] = lambda: graph
    try:
        response = client.post("/api/assistant/chat", json={
            "user_id": USER, "message": "Explain SQL JOINs with an example"})
    finally:
        app.dependency_overrides.pop(get_assistant_graph, None)

    assert response.status_code == 200
    prompt = env["stub"].prompts[0]
    assert "Prefers simple explanations" in prompt
    assert "SQL" in prompt and "Long-term memory summary" in prompt


def test_assistant_continues_without_memory(memory_env):
    env = memory_env
    graph = _assistant_graph(env, lambda: NullCollection(), lambda: NullCollection())
    app.dependency_overrides[get_assistant_graph] = lambda: graph
    try:
        response = client.post("/api/assistant/chat", json={
            "user_id": USER, "message": "Explain SQL JOINs with an example"})
    finally:
        app.dependency_overrides.pop(get_assistant_graph, None)

    assert response.status_code == 200
    assert "Student feedback memory" not in env["stub"].prompts[0]  # nothing invented
