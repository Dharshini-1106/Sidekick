"""Phase 13 session history / comparison tests — fake collections only.

Seeds mirror the REAL document shapes written by Phases 9-12
(learning_sessions snapshots, messages, feedback with session_id,
assessment_results with backend-computed marks) and assert the API
reports exactly what was stored: missing sessions/feedback/attempts/
guidance stay empty or unavailable, users never see each other's data,
and Session 1 vs 5 changes cite the stored evidence.
"""

import copy
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.api.routes.feedback import get_feedback_collection
from app.api.routes.practice import get_assessment_results_collection
from app.api.routes.sessions import (
    get_learning_sessions_collection,
    get_messages_collection,
)
from app.db.mongodb import DatabaseConnectionError
from app.main import app

client = TestClient(app)

BASE = datetime(2026, 1, 1, 9, 0, tzinfo=timezone.utc)


def at(day, hour=12):
    return BASE + timedelta(days=day, hours=hour - 9)


class FakeCursor:
    def __init__(self, docs):
        self._docs = list(docs)

    def sort(self, key, direction):
        self._docs.sort(key=lambda d: d.get(key) or datetime.min.replace(tzinfo=timezone.utc),
                        reverse=direction == -1)
        return self

    def limit(self, n):
        self._docs = self._docs[:n]
        return self

    def __iter__(self):
        return iter(self._docs)


class FakeCollection:
    def __init__(self):
        self.documents: list[dict] = []

    def insert_one(self, document):
        self.documents.append(copy.deepcopy(document))

    def find(self, query):
        return FakeCursor([d for d in self.documents
                           if all(d.get(k) == v for k, v in query.items())])

    def find_one(self, query, sort=None):
        matches = [d for d in self.documents
                   if all(d.get(k) == v for k, v in query.items())]
        return copy.deepcopy(matches[0]) if matches else None


class RaisingCollection:
    def find(self, query):
        raise DatabaseConnectionError("fake db down")

    def find_one(self, query, sort=None):
        raise DatabaseConnectionError("fake db down")


@pytest.fixture
def session_env():
    env = {
        "sessions": FakeCollection(),
        "messages": FakeCollection(),
        "feedback": FakeCollection(),
        "assessments": FakeCollection(),
    }
    app.dependency_overrides[get_learning_sessions_collection] = lambda: env["sessions"]
    app.dependency_overrides[get_messages_collection] = lambda: env["messages"]
    app.dependency_overrides[get_feedback_collection] = lambda: env["feedback"]
    app.dependency_overrides[get_assessment_results_collection] = lambda: env["assessments"]
    yield env
    for dep in (get_learning_sessions_collection, get_messages_collection,
                get_feedback_collection, get_assessment_results_collection):
        app.dependency_overrides.pop(dep, None)


_counter = [0]


def seed_session(env, user_id, number, session_id, style="simple", guidance=None,
                 topics=None, day=0):
    snapshot = {"explanation_style": style}
    if guidance:
        snapshot["adaptive_guidance"] = guidance
    env["sessions"].insert_one({
        "user_id": user_id,
        "session_id": session_id,
        "session_number": number,
        "started_at": at(day, 9),
        "ended_at": None,
        "last_activity_at": at(day, 18),
        "goal_text": "",
        "topics_covered": topics or [],
        "preferences_snapshot": snapshot,
        "summary": "",
    })


def seed_message(env, user_id, session_id, day=0):
    _counter[0] += 1
    env["messages"].insert_one({
        "user_id": user_id, "session_id": session_id, "role": "user",
        "content": f"question {_counter[0]}", "created_at": at(day),
    })


def seed_feedback(env, user_id, session_id, rating=2, comment="", topic="SQL", day=40):
    _counter[0] += 1
    env["feedback"].insert_one({
        "user_id": user_id, "feedback_id": f"fb-{_counter[0]}", "session_id": session_id,
        "category": "explanation", "rating": rating, "comment": comment,
        "likes_simple_examples": True, "topic": topic, "difficulty_note": None,
        "wants_more_practice": None, "created_at": at(day, 17),
    })


def seed_attempt(env, user_id, session_id, topic, difficulty, percent, when):
    _counter[0] += 1
    env["assessments"].insert_one({
        "user_id": user_id, "session_id": session_id, "question_id": f"q-{_counter[0]}",
        "topic": topic, "difficulty": difficulty, "question_type": "mcq",
        "user_answer": "x", "is_correct": percent == 100,
        "marks_awarded": percent / 10, "max_marks": 10, "feedback": "",
        "key_concepts_covered": [], "missing_points": [],
        "correct_answer": "a", "explanation": "e", "evaluated_at": when,
    })


def seed_full_journey(env, user_id="learner"):
    """Session 1 (day 0, no guidance/feedback) ... Session 5 (day 40,
    adaptive guidance frozen, simple-explanation feedback, strong scores)."""
    seed_session(env, user_id, 1, "sess-1", style="simple", topics=["SQL"], day=0)
    seed_session(env, user_id, 5, "sess-5", style="simple",
                 guidance=["Use simple explanations in short sentences."],
                 topics=["SQL", "Java"], day=40)
    seed_message(env, user_id, "sess-1", day=0)
    seed_message(env, user_id, "sess-1", day=0)
    seed_message(env, user_id, "sess-5", day=40)
    # Session 1 linked attempts: SQL easy, avg 50%.
    seed_attempt(env, user_id, "sess-1", "SQL", "easy", 40, at(0, 12))
    seed_attempt(env, user_id, "sess-1", "SQL", "easy", 60, at(0, 13))
    # Unlinked practice between sessions (pre-existing Phase 10 behaviour:
    # practice questions carry session_id=None) — strong Java scores.
    for day, pct in [(10, 90), (11, 95), (12, 100)]:
        seed_attempt(env, user_id, None, "Java", "medium", pct, at(day))
    # Session 5 linked attempts: Java medium, avg 95%.
    seed_attempt(env, user_id, "sess-5", "Java", "medium", 90, at(40, 12))
    seed_attempt(env, user_id, "sess-5", "Java", "medium", 100, at(40, 13))
    # Session 5 feedback asking for simple explanations.
    seed_feedback(env, user_id, "sess-5", comment="Too complicated, explain simply.", day=40)
    seed_feedback(env, user_id, "sess-5", comment="Explain in simple words please.", day=40)


# ------------------------------------------------------------------- history

def test_user_with_no_sessions(session_env):
    data = client.get("/api/sessions/ghost").json()
    assert data == {"user_id": "ghost", "count": 0, "sessions": []}

    compare = client.get("/api/sessions/ghost/compare").json()
    assert compare["available"] is False
    assert compare["session_a"] is None and compare["session_b"] is None
    assert compare["missing_sessions"] == [
        "Session 1 was not found for this user.",
        "Session 5 was not found for this user.",
    ]
    assert compare["changes"] == []

    assert client.get("/api/sessions/ghost/1").status_code == 404


def test_user_with_only_session_1(session_env):
    seed_session(session_env, "u1", 1, "sess-1", topics=["SQL"], day=0)

    data = client.get("/api/sessions/u1").json()
    assert data["count"] == 1
    only = data["sessions"][0]
    assert only["session_number"] == 1 and only["topics_covered"] == ["SQL"]
    # Missing evidence stays honestly empty/unavailable.
    assert only["feedback"]["count"] == 0 and only["feedback"]["entries"] == []
    assert only["feedback"]["average_rating"] is None
    assert only["assessments"]["attempts"] == 0
    assert only["assessments"]["average_percent"] is None
    assert only["adaptive_guidance"] == []
    assert only["recommended_difficulty"]["sufficient_data"] is False
    assert only["recommended_difficulty"]["recommended_difficulty"] is None

    compare = client.get("/api/sessions/u1/compare").json()
    assert compare["available"] is False
    assert compare["session_a"]["session_number"] == 1
    assert compare["session_b"] is None
    assert compare["missing_sessions"] == ["Session 5 was not found for this user."]


def test_sessions_are_chronological(session_env):
    for number in (3, 1, 2):  # inserted out of order on purpose
        seed_session(session_env, "u1", number, f"sess-{number}", day=number * 10)
    data = client.get("/api/sessions/u1").json()
    assert [s["session_number"] for s in data["sessions"]] == [1, 2, 3]


def test_session_detail_endpoint_and_404(session_env):
    seed_full_journey(session_env)

    detail = client.get("/api/sessions/learner/5")
    assert detail.status_code == 200
    body = detail.json()
    assert body["session_number"] == 5 and body["session_id"] == "sess-5"
    assert body["message_count"] == 1
    assert "_id" not in body

    missing = client.get("/api/sessions/learner/99")
    assert missing.status_code == 404
    assert "Session 99 was not found" in missing.json()["detail"]


# --------------------------------------------------------------- comparison

def test_session1_vs_session5_uses_actual_stored_data(session_env):
    seed_full_journey(session_env)

    compare = client.get("/api/sessions/learner/compare").json()
    assert compare["available"] is True
    assert compare["missing_sessions"] == []
    a, b = compare["session_a"], compare["session_b"]

    # Session 1: stored snapshot/topics, no feedback, SQL attempts avg 50%.
    assert a["explanation_style"] == "simple"
    assert a["topics_covered"] == ["SQL"]
    assert a["feedback"]["count"] == 0
    assert a["assessments"]["attempts"] == 2
    assert a["assessments"]["average_percent"] == 50
    assert a["assessments"]["topics"] == ["SQL"]
    # Only 2 attempts existed by Session 1's end -> no difficulty guess.
    assert a["recommended_difficulty"]["sufficient_data"] is False
    assert a["recommended_difficulty"]["recommended_difficulty"] is None

    # Session 5: frozen guidance, 2 simple-explanation feedbacks, Java avg 95%.
    assert b["adaptive_guidance"] == ["Use simple explanations in short sentences."]
    assert b["feedback"]["count"] == 2
    assert b["feedback"]["average_rating"] == 2
    assert "Too complicated, explain simply." in [e["comment"] for e in b["feedback"]["entries"]]
    assert b["assessments"]["attempts"] == 2
    assert b["assessments"]["average_percent"] == 95
    assert b["assessments"]["topics"] == ["Java"]
    # Cumulative attempts by Session 5 are strong at medium -> hard.
    assert b["recommended_difficulty"]["sufficient_data"] is True
    assert b["recommended_difficulty"]["recommended_difficulty"] == "hard"
    assert b["recommended_difficulty"]["source"] == "recomputed_from_attempts_up_to_session_end"

    # Changes cite the stored evidence; no invented improvement claim.
    changes = " ".join(compare["changes"])
    assert "Adaptive guidance appeared in Session 5" in changes
    assert "Use simple explanations in short sentences." in changes
    assert "Feedback submitted during the session: 0" in changes
    assert '"Too complicated, explain simply." (rating 2/5)' in changes
    assert "50%" in changes and "95%" in changes
    assert "Topics practised in Session 5" in changes and "Java" in changes


def test_compare_custom_session_numbers(session_env):
    seed_session(session_env, "u1", 1, "s1", day=0)
    seed_session(session_env, "u1", 3, "s3", style="detailed", day=20)

    compare = client.get("/api/sessions/u1/compare?first=1&second=3").json()
    assert compare["available"] is True
    assert compare["session_a"]["session_number"] == 1
    assert compare["session_b"]["session_number"] == 3
    assert compare["session_b"]["explanation_style"] == "detailed"
    assert any("Explanation style changed" in c for c in compare["changes"])


def test_missing_guidance_and_feedback_reported_honestly(session_env):
    seed_session(session_env, "u1", 1, "s1", day=0)
    seed_session(session_env, "u1", 5, "s5", day=40)  # no guidance, no feedback, no attempts

    compare = client.get("/api/sessions/u1/compare").json()
    assert compare["available"] is True
    assert compare["session_b"]["adaptive_guidance"] == []
    assert compare["session_b"]["feedback"]["count"] == 0
    assert compare["session_b"]["assessments"]["attempts"] == 0
    assert compare["changes"] == [
        "No differences were recorded between these two sessions in the stored fields compared."
    ]


# ------------------------------------------------------------------ isolation

def test_sessions_never_mix_between_users(session_env):
    seed_full_journey(session_env, user_id="learner")
    # Another user reusing the same session_id strings with own feedback.
    seed_session(session_env, "other", 1, "sess-1", day=0)
    seed_feedback(session_env, "other", "sess-1", rating=5, comment="Great detailed answer.", day=0)
    seed_attempt(session_env, "other", "sess-1", "DSA", "hard", 100, at(0, 12))

    learner = client.get("/api/sessions/learner/1").json()
    assert learner["feedback"]["count"] == 0  # other's feedback not counted
    assert learner["assessments"]["topics"] == ["SQL"]  # other's DSA attempt excluded

    other = client.get("/api/sessions/other/1").json()
    assert other["feedback"]["count"] == 1
    assert other["assessments"]["topics"] == ["DSA"]

    assert client.get("/api/sessions/other/5").status_code == 404
    assert client.get("/api/sessions/other").json()["count"] == 1


# ------------------------------------------------------------------ db failure

def test_database_failure_returns_503(session_env):
    app.dependency_overrides[get_learning_sessions_collection] = lambda: RaisingCollection()
    try:
        assert client.get("/api/sessions/u1").status_code == 503
        assert client.get("/api/sessions/u1/compare").status_code == 503
        assert client.get("/api/sessions/u1/1").status_code == 503
    finally:
        app.dependency_overrides.pop(get_learning_sessions_collection, None)
