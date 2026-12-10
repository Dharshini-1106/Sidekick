"""Phase 12 adaptive tests — fake collections + stub Gemini.

The centrepiece is test_two_histories_produce_opposite_recommendations:
a struggling learner (repeated low SQL scores + simple-explanation
feedback) must adapt DOWN to Easy with a high-priority SQL revision,
while a strong learner (consistently high Java scores) must adapt UP to
Hard — proving behaviour changes with real history, not fixed output.
"""

import copy
import json
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.agent.graph import build_assistant_graph, build_practice_generation_graph
from app.api.routes.assistant import get_assistant_graph
from app.api.routes.feedback import (
    get_feedback_collection,
    get_learning_preferences_collection,
    get_long_term_memory_collection,
)
from app.api.routes.practice import (
    get_assessment_results_collection,
    get_practice_generation_graph,
)
from app.db.mongodb import DatabaseConnectionError
from app.main import app

client = TestClient(app)

BASE_DAY = datetime(2026, 1, 1, tzinfo=timezone.utc)

MCQ_JSON = json.dumps({"questions": [{
    "question": "Which keyword declares a Java class?",
    "options": ["class", "struct", "func", "make"],
    "correct_answer": "class",
    "explanation": "Java uses the class keyword.",
    "marks": 2,
}]})


class FakeCursor:
    def __init__(self, docs):
        self._docs = list(docs)

    def sort(self, key, direction):
        self._docs.sort(key=lambda d: d.get(key), reverse=d == -1 if False else direction == -1)
        return self

    def limit(self, n):
        self._docs = self._docs[:n]
        return self

    def __iter__(self):
        return iter(self._docs)


class FakeCollection:
    """Generic fake: insert/find/find_one/update_one, scoped by equality."""

    def __init__(self):
        self.documents: list[dict] = []

    def insert_one(self, document):
        self.documents.append(copy.deepcopy(document))

    def find(self, query):
        return FakeCursor([d for d in self.documents if all(d.get(k) == v for k, v in query.items())])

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


class RaisingCollection:
    def find(self, query):
        raise DatabaseConnectionError("fake db down")

    def find_one(self, query, sort=None):
        raise DatabaseConnectionError("fake db down")

    def insert_one(self, document):
        raise DatabaseConnectionError("fake db down")


class NoBoolCollection(FakeCollection):
    """Real PyMongo Collections raise NotImplementedError on bool()."""

    def __bool__(self):
        raise NotImplementedError("Collection objects do not implement truth value testing")


class StubGemini:
    def __init__(self, text=MCQ_JSON):
        self.text = text
        self.error = None
        self.prompts: list[str] = []

    def generate(self, prompt: str) -> str:
        self.prompts.append(prompt)
        if self.error is not None:
            raise self.error
        return self.text


@pytest.fixture
def adaptive_env():
    env = {
        "feedback": FakeCollection(),
        "preferences": FakeCollection(),
        "memory": FakeCollection(),
        "assessments": FakeCollection(),
        "questions": FakeCollection(),
        "profiles": FakeCollection(),
        "plans": FakeCollection(),
        "messages": FakeCollection(),
        "sessions": FakeCollection(),
        "stub": StubGemini(),
    }
    app.dependency_overrides[get_feedback_collection] = lambda: env["feedback"]
    app.dependency_overrides[get_learning_preferences_collection] = lambda: env["preferences"]
    app.dependency_overrides[get_long_term_memory_collection] = lambda: env["memory"]
    app.dependency_overrides[get_assessment_results_collection] = lambda: env["assessments"]
    yield env
    for dep in (
        get_feedback_collection, get_learning_preferences_collection,
        get_long_term_memory_collection, get_assessment_results_collection,
        get_practice_generation_graph, get_assistant_graph,
    ):
        app.dependency_overrides.pop(dep, None)


_counter = [0]


def seed_attempt(env, user_id, topic, difficulty, percent, day):
    _counter[0] += 1
    env["assessments"].insert_one({
        "user_id": user_id,
        "session_id": None,
        "question_id": f"q-{_counter[0]}",
        "topic": topic,
        "difficulty": difficulty,
        "question_type": "mcq",
        "user_answer": "x",
        "is_correct": percent == 100,
        "marks_awarded": percent / 10,  # max_marks 10 -> percent/10 marks
        "max_marks": 10,
        "feedback": "",
        "key_concepts_covered": [],
        "missing_points": [],
        "correct_answer": "a",
        "explanation": "e",
        "evaluated_at": BASE_DAY + timedelta(days=day),
    })


def seed_history(env, user_id, topic, difficulty, percents):
    for day, pct in enumerate(percents, start=1):
        seed_attempt(env, user_id, topic, difficulty, pct, day)


def submit_feedback(env, user_id, comment, topic="", rating=2):
    response = client.post("/api/feedback", json={
        "user_id": user_id, "category": "explanation", "rating": rating,
        "comment": comment, "topic": topic,
    })
    assert response.status_code == 201
    return response


def get_adaptive(user_id):
    response = client.get(f"/api/adaptive/{user_id}")
    assert response.status_code == 200
    return response.json()


def rec_for(data, topic):
    return next((r for r in data["topic_recommendations"] if r["topic"] == topic), None)


# ---------------------------------------------------------- difficulty rules

def test_no_history_is_insufficient_and_honest(adaptive_env):
    data = get_adaptive("ghost")
    assert data["sufficient_data"] is False
    assert data["recommended_difficulty"] is None
    assert data["attempts_reviewed"] == 0
    assert "at least 3" in data["difficulty_reason"]
    assert data["topic_recommendations"] == [] and data["weak_topics"] == []
    assert data["teaching_recommendations"] == []


def test_single_low_score_triggers_no_strong_adaptation(adaptive_env):
    seed_attempt(adaptive_env, "u1", "SQL", "easy", 0, 1)
    data = get_adaptive("u1")
    assert data["sufficient_data"] is False
    assert data["recommended_difficulty"] is None
    assert rec_for(data, "SQL") is None  # 1 attempt < 2 needed for a topic rec


def test_repeated_low_scores_recommend_easy_and_revision(adaptive_env):
    seed_history(adaptive_env, "u1", "SQL", "easy", [10, 20, 30])
    data = get_adaptive("u1")
    assert data["sufficient_data"] is True
    assert data["recommended_difficulty"] == "easy"
    assert data["average_score_percent"] == 20
    rec = rec_for(data, "SQL")
    assert rec["priority"] == "high"
    assert "Revise SQL" in rec["action"]
    assert rec["evidence"]["attempts"] == 3 and rec["evidence"]["incorrect_attempts"] == 3
    assert "SQL" in data["weak_topics"]


def test_consistently_high_scores_step_up_difficulty(adaptive_env):
    seed_history(adaptive_env, "u1", "Java", "medium", [90, 100, 80, 90])
    data = get_adaptive("u1")
    assert data["recommended_difficulty"] == "hard"
    assert data["average_score_percent"] == 90
    rec = rec_for(data, "Java")
    assert rec["priority"] == "low" and "strong" in rec["action"]


def test_mixed_performance_maintains_level(adaptive_env):
    seed_history(adaptive_env, "u1", "Python", "medium", [50, 70, 60, 80])
    data = get_adaptive("u1")
    assert data["recommended_difficulty"] == "medium"
    assert data["average_score_percent"] == 65
    assert data["score_trend"] == "steady" or data["score_trend"] == "improving"


def test_declining_and_improving_trends(adaptive_env):
    seed_history(adaptive_env, "down", "DSA", "medium", [90, 80, 40, 30])
    seed_history(adaptive_env, "up", "DSA", "medium", [30, 40, 80, 90])
    assert get_adaptive("down")["score_trend"] == "declining"
    assert get_adaptive("up")["score_trend"] == "improving"


# ------------------------------------------- two histories, opposite results

def test_two_histories_produce_opposite_recommendations(adaptive_env):
    env = adaptive_env
    # History A: struggling with SQL + asks twice for simple explanations.
    seed_history(env, "learner-a", "SQL", "easy", [20, 30, 40, 30])
    submit_feedback(env, "learner-a", "Too complicated, please explain in simple words.", topic="SQL")
    submit_feedback(env, "learner-a", "Explain simply please, this is confusing.", topic="SQL")
    # History B: comfortably strong at medium Java.
    seed_history(env, "learner-b", "Java", "medium", [90, 100, 80, 90])

    a = get_adaptive("learner-a")
    b = get_adaptive("learner-b")

    # A adapts DOWN + gets teaching guidance + SQL flagged high priority.
    assert a["recommended_difficulty"] == "easy"
    assert a["average_score_percent"] == 30
    assert "Prefers simple explanations" in a["confirmed_preferences"]
    assert any("simple" in line.lower() for line in a["teaching_recommendations"])
    sql_rec = rec_for(a, "SQL")
    assert sql_rec["priority"] == "high"
    assert sql_rec["evidence"]["source"] == "assessments+feedback"
    assert sql_rec["evidence"]["feedback_reports"] == 2

    # B adapts UP, no weak topics, no invented teaching preferences.
    assert b["recommended_difficulty"] == "hard"
    assert b["average_score_percent"] == 90
    assert b["weak_topics"] == []
    assert b["confirmed_preferences"] == []
    assert rec_for(b, "Java")["priority"] == "low"

    # The observable behaviour genuinely differs between the two learners.
    assert a["recommended_difficulty"] != b["recommended_difficulty"]


# ------------------------------------------------- feedback-driven guidance

def test_feedback_only_difficult_topic_recommendation(adaptive_env):
    submit_feedback(adaptive_env, "u1", "DSA is confusing, hard to understand.", topic="DSA")
    submit_feedback(adaptive_env, "u1", "I struggle with DSA, not clear.", topic="DSA")

    data = get_adaptive("u1")
    assert data["sufficient_data"] is False  # no attempts yet (difficulty)
    rec = rec_for(data, "DSA")
    assert rec is not None and rec["priority"] == "medium"
    assert rec["evidence"]["source"] == "feedback"
    assert rec["evidence"]["feedback_reports"] == 2
    assert "DSA" in data["weak_topics"]


def test_contradictory_feedback_removes_teaching_guidance(adaptive_env):
    submit_feedback(adaptive_env, "u1", "Too complicated, explain simply.")
    submit_feedback(adaptive_env, "u1", "Explain in simple words please.")
    assert any("simple" in line.lower() for line in get_adaptive("u1")["teaching_recommendations"])

    submit_feedback(adaptive_env, "u1", "Please give a detailed explanation, too short.", rating=5, topic="")
    submit_feedback(adaptive_env, "u1", "More detail please, explain more.", rating=5, topic="")

    data = get_adaptive("u1")
    assert "Prefers simple explanations" not in data["confirmed_preferences"]
    assert not any("simple explanations in short" in line for line in data["teaching_recommendations"])


def test_adaptive_db_failure_503(adaptive_env):
    app.dependency_overrides[get_assessment_results_collection] = lambda: RaisingCollection()
    try:
        assert client.get("/api/adaptive/u1").status_code == 503
    finally:
        app.dependency_overrides.pop(get_assessment_results_collection, None)


def test_recommendations_work_with_pymongo_like_collections():
    """Regression (caught by live Atlas check): build_recommendations_for_user
    must not truth-test collections — real PyMongo Collection.__bool__ raises."""
    from app.services.adaptive_service import build_recommendations_for_user

    result = build_recommendations_for_user(
        NoBoolCollection(), NoBoolCollection(), NoBoolCollection(), NoBoolCollection(), "u1"
    )
    assert result["sufficient_data"] is False
    assert result["topic_recommendations"] == []


# ------------------------------------------------- practice generation modes

def _generation_graph(env, assessments_provider=None):
    return build_practice_generation_graph(
        gemini_service=env["stub"],
        profile_collection_provider=lambda: env["profiles"],
        plans_collection_provider=lambda: env["plans"],
        questions_collection_provider=lambda: env["questions"],
        assessments_collection_provider=assessments_provider or (lambda: env["assessments"]),
        preferences_collection_provider=lambda: env["preferences"],
        memory_collection_provider=lambda: env["memory"],
        feedback_collection_provider=lambda: env["feedback"],
    )


def _generate(env, difficulty, user_id):
    return client.post("/api/practice/generate", json={
        "user_id": user_id, "topic": "Java", "difficulty": difficulty,
        "question_type": "mcq", "count": 1,
    })


def test_practice_adaptive_generation_uses_recommended_difficulty(adaptive_env):
    env = adaptive_env
    seed_history(env, "strong", "Java", "medium", [90, 100, 80, 90])
    graph = _generation_graph(env)
    app.dependency_overrides[get_practice_generation_graph] = lambda: graph
    try:
        response = _generate(env, "adaptive", "strong")
    finally:
        app.dependency_overrides.pop(get_practice_generation_graph, None)

    assert response.status_code == 201
    data = response.json()
    assert data["difficulty"] == "hard"
    assert data["difficulty_selection"] == "adaptive"
    assert "90%" in data["difficulty_reason"]  # evidence explained to student
    assert env["questions"].documents[0]["difficulty"] == "hard"  # actually used
    assert "Difficulty: hard" in env["stub"].prompts[0]
    assert "correct_answer" not in data["questions"][0]  # Phase 10 security kept


def test_practice_manual_difficulty_overrides_recommendation(adaptive_env):
    env = adaptive_env
    seed_history(env, "strong", "Java", "medium", [90, 100, 80, 90])  # would suggest hard
    graph = _generation_graph(env)
    app.dependency_overrides[get_practice_generation_graph] = lambda: graph
    try:
        response = _generate(env, "easy", "strong")  # student chose easy
    finally:
        app.dependency_overrides.pop(get_practice_generation_graph, None)

    assert response.status_code == 201
    assert response.json()["difficulty"] == "easy"
    assert response.json()["difficulty_selection"] == "manual"


def test_practice_adaptive_insufficient_history_falls_back_medium(adaptive_env):
    env = adaptive_env
    graph = _generation_graph(env)
    app.dependency_overrides[get_practice_generation_graph] = lambda: graph
    try:
        response = _generate(env, "adaptive", "new-user")
    finally:
        app.dependency_overrides.pop(get_practice_generation_graph, None)

    assert response.status_code == 201
    data = response.json()
    assert data["difficulty"] == "medium"
    assert data["difficulty_selection"] == "adaptive"
    assert "at least 3" in data["difficulty_reason"]


def test_practice_adaptive_db_failure_503_nothing_generated(adaptive_env):
    env = adaptive_env
    graph = _generation_graph(env, assessments_provider=lambda: RaisingCollection())
    app.dependency_overrides[get_practice_generation_graph] = lambda: graph
    try:
        response = _generate(env, "adaptive", "anyone")
    finally:
        app.dependency_overrides.pop(get_practice_generation_graph, None)

    assert response.status_code == 503
    assert env["stub"].prompts == []  # Gemini never called
    assert env["questions"].documents == []


# ------------------------------------------------------- assistant context

def _assistant_graph_with(env):
    profile = {  # minimal fakes profile looked up by user_id in FakeCollection
        "user_id": "learner-a", "target_role": "Java Developer",
        "programming_languages": ["Java"], "current_skills": [],
        "difficult_topics": [], "preparation_goals": [],
        "explanation_style": "simple", "learning_method": "examples",
        "study_time_minutes": 60,
    }
    env["profiles"].insert_one(profile)
    return build_assistant_graph(
        gemini_service=env["stub"],
        profile_collection_provider=lambda: env["profiles"],
        plans_collection_provider=lambda: env["plans"],
        messages_collection_provider=lambda: env["messages"],
        sessions_collection_provider=lambda: env["sessions"],
        preferences_collection_provider=lambda: env["preferences"],
        memory_collection_provider=lambda: env["memory"],
        assessments_collection_provider=lambda: env["assessments"],
        feedback_collection_provider=lambda: env["feedback"],
    )


def test_assistant_prompt_uses_adaptive_context_and_snapshots_it(adaptive_env):
    env = adaptive_env
    seed_history(env, "learner-a", "SQL", "easy", [20, 30, 40, 30])
    submit_feedback(env, "learner-a", "Too complicated, please explain in simple words.", topic="SQL")
    submit_feedback(env, "learner-a", "Explain simply please.", topic="SQL")

    graph = _assistant_graph_with(env)
    app.dependency_overrides[get_assistant_graph] = lambda: graph
    try:
        response = client.post("/api/assistant/chat", json={
            "user_id": "learner-a", "message": "Explain SQL JOINs with an example"})
    finally:
        app.dependency_overrides.pop(get_assistant_graph, None)

    assert response.status_code == 200
    prompt = env["stub"].prompts[0]
    assert "Adaptive guidance" in prompt
    assert "Use simple explanations" in prompt
    assert "Recommended practice difficulty: Easy" in prompt
    assert "SQL" in prompt
    # Transparency: the session snapshot froze the guidance actually used.
    snapshot = env["sessions"].documents[0]["preferences_snapshot"]
    assert any("simple" in line.lower() for line in snapshot["adaptive_guidance"])


def test_assistant_without_data_has_no_adaptive_block(adaptive_env):
    env = adaptive_env
    graph = _assistant_graph_with(env)
    app.dependency_overrides[get_assistant_graph] = lambda: graph
    try:
        response = client.post("/api/assistant/chat", json={
            "user_id": "learner-a", "message": "Explain SQL JOINs with an example"})
    finally:
        app.dependency_overrides.pop(get_assistant_graph, None)

    assert response.status_code == 200
    assert "Adaptive guidance" not in env["stub"].prompts[0]
    # Session snapshot stays exactly as before when no guidance applied.
    assert env["sessions"].documents[0]["preferences_snapshot"] == {"explanation_style": "simple"}
