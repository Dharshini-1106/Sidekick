"""Phase 10 practice tests — fake collections + stub AI provider, no real DB/key."""

import copy
import json
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.agent.graph import build_practice_evaluation_graph, build_practice_generation_graph
from app.api.routes.practice import (
    get_assessment_results_collection,
    get_practice_evaluation_graph,
    get_practice_generation_graph,
)
from app.db.mongodb import DatabaseConnectionError
from app.main import app
from app.services.openrouter_service import OpenRouterNotConfigured, OpenRouterRequestError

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
    "phases": [{"phase_number": 2, "name": "SQL", "weeks": "Week 4-8", "topics": ["SQL JOINs"]}],
}

MCQ_QUESTIONS = [
    {
        "question": "Which SQL clause filters rows after grouping?",
        "options": ["WHERE", "HAVING", "ORDER BY", "LIMIT"],
        "correct_answer": "HAVING",
        "explanation": "HAVING filters groups after GROUP BY runs; WHERE filters rows before grouping.",
        "marks": 2,
    },
    {
        "question": "Which JOIN returns only rows matching in both tables?",
        "options": ["LEFT JOIN", "RIGHT JOIN", "INNER JOIN", "FULL JOIN"],
        "correct_answer": "INNER JOIN",
        "explanation": "INNER JOIN keeps only rows with a match on both sides.",
        "marks": 2,
    },
]

SHORT_QUESTION = {
    "question": "Explain what an index is in a database.",
    "options": [],
    "correct_answer": "An index is a data structure that speeds up lookups by storing sorted keys pointing to rows, like a book index.",
    "explanation": "Indexes trade extra storage and slower writes for much faster reads.",
    "marks": 5,
}

EVAL_JSON = {
    "is_correct": False,
    "score_percent": 40,
    "feedback": "Good start — you mentioned faster lookups. Add what an index stores to score higher.",
    "key_concepts_covered": ["faster lookups"],
    "missing_points": ["sorted keys pointing to rows", "trade-off with writes"],
}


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


class FakeQuestionsCollection:
    def __init__(self):
        self.documents: list[dict] = []

    def insert_one(self, document):
        self.documents.append(copy.deepcopy(document))

    def find_one(self, query, sort=None):
        for doc in self.documents:
            if all(doc.get(k) == v for k, v in query.items()):
                return copy.deepcopy(doc)
        return None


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


class FakeAssessmentsCollection:
    def __init__(self):
        self.documents: list[dict] = []

    def insert_one(self, document):
        self.documents.append(copy.deepcopy(document))

    def find(self, query):
        matches = [d for d in self.documents if all(d.get(k) == v for k, v in query.items())]
        return FakeCursor(matches)


class StubAI:
    def __init__(self, text="", error=None):
        self.text = text
        self.error = error
        self.prompts: list[str] = []

    def generate(self, prompt: str) -> str:
        self.prompts.append(prompt)
        if self.error is not None:
            raise self.error
        return self.text


@pytest.fixture
def practice_env():
    env = {
        "profiles": FakeProfileCollection(profiles=[PROFILE]),
        "plans": FakePlansCollection(plans=[PLAN]),
        "questions": FakeQuestionsCollection(),
        "assessments": FakeAssessmentsCollection(),
        "stub": StubAI(),
    }
    gen_graph = build_practice_generation_graph(
        ai_service=env["stub"],
        profile_collection_provider=lambda: env["profiles"],
        plans_collection_provider=lambda: env["plans"],
        questions_collection_provider=lambda: env["questions"],
    )
    eval_graph = build_practice_evaluation_graph(
        ai_service=env["stub"],
        questions_collection_provider=lambda: env["questions"],
        assessments_collection_provider=lambda: env["assessments"],
    )
    app.dependency_overrides[get_practice_generation_graph] = lambda: gen_graph
    app.dependency_overrides[get_practice_evaluation_graph] = lambda: eval_graph
    app.dependency_overrides[get_assessment_results_collection] = lambda: env["assessments"]
    yield env
    for dep in (get_practice_generation_graph, get_practice_evaluation_graph, get_assessment_results_collection):
        app.dependency_overrides.pop(dep, None)


def generate(env, topic="SQL", difficulty="medium", qtype="mcq", count=2, user_id="test-user-001"):
    return client.post(
        "/api/practice/generate",
        json={"user_id": user_id, "topic": topic, "difficulty": difficulty,
              "question_type": qtype, "count": count},
    )


def generate_mcq(env, user_id="test-user-001"):
    env["stub"].error = None
    env["stub"].text = json.dumps({"questions": MCQ_QUESTIONS})
    response = generate(env, user_id=user_id)
    assert response.status_code == 201
    return response.json()["questions"]


def submit(env, question_id, answer, user_id="test-user-001"):
    return client.post(
        "/api/practice/submit",
        json={"user_id": user_id, "question_id": question_id, "answer": answer},
    )


# --------------------------------------------------------------- generation

def test_generate_mcq_success_saved_and_answers_hidden(practice_env):
    env = practice_env
    questions = generate_mcq(env)

    assert len(questions) == 2
    first = questions[0]
    assert first["question_id"] and first["topic"] == "SQL"
    assert first["difficulty"] == "medium" and first["question_type"] == "mcq"
    assert first["options"] == ["WHERE", "HAVING", "ORDER BY", "LIMIT"]
    assert first["marks"] == 2
    # Security: no answers or explanations anywhere in the response.
    for q in questions:
        assert "correct_answer" not in q and "explanation" not in q
    assert "filters groups after GROUP BY" not in json.dumps(questions)
    # Backend saved them WITH answers (backend-only):
    saved = env["questions"].documents
    assert len(saved) == 2 and saved[0]["correct_answer"] == "HAVING"
    assert "explanation" in saved[0]
    # Prompt used real profile + plan facts:
    prompt = env["stub"].prompts[0]
    assert "Java Developer" in prompt and "SQL" in prompt and "2" in prompt


def test_generate_short_answer_success(practice_env):
    env = practice_env
    env["stub"].text = json.dumps({"questions": [SHORT_QUESTION]})

    response = generate(env, qtype="short_answer", count=1)
    assert response.status_code == 201
    question = response.json()["questions"][0]
    assert question["question_type"] == "short_answer"
    assert question["options"] == []
    assert "correct_answer" not in question
    assert env["questions"].documents[0]["marks"] == 5


def test_generate_without_profile_still_works(practice_env):
    env = practice_env
    env["stub"].text = json.dumps({"questions": MCQ_QUESTIONS})
    response = generate(env, user_id="ghost-user")
    assert response.status_code == 201
    assert "No saved student profile is available" in env["stub"].prompts[0]


@pytest.mark.parametrize(
    "bad_text",
    [
        "This is not JSON",
        json.dumps({"questions": MCQ_QUESTIONS[:1]}),  # wrong count (asked 2)
        json.dumps({"questions": [
            {**MCQ_QUESTIONS[0], "options": ["WHERE", "HAVING", "LIMIT"]},
            MCQ_QUESTIONS[1],
        ]}),  # MCQ with only 3 options
        json.dumps({"questions": [
            {**MCQ_QUESTIONS[0], "correct_answer": "GROUP BY"},
            MCQ_QUESTIONS[1],
        ]}),  # correct answer not among options
    ],
)
def test_generate_invalid_ai_output_502_saves_nothing(practice_env, bad_text):
    practice_env["stub"].text = bad_text
    response = generate(practice_env)
    assert response.status_code == 502
    assert practice_env["questions"].documents == []


def test_generate_ai_not_configured_503(practice_env):
    practice_env["stub"].error = OpenRouterNotConfigured("no key")
    assert generate(practice_env).status_code == 503
    assert practice_env["questions"].documents == []


def test_generate_ai_failure_502(practice_env):
    practice_env["stub"].error = OpenRouterRequestError("provider down")
    response = generate(practice_env)
    assert response.status_code == 502
    assert "provider down" not in response.text


def test_generate_database_unavailable_503(practice_env):
    env = practice_env
    graph = build_practice_generation_graph(
        ai_service=env["stub"],
        profile_collection_provider=lambda: RaisingProfileCollection(),
        plans_collection_provider=lambda: env["plans"],
        questions_collection_provider=lambda: env["questions"],
    )
    app.dependency_overrides[get_practice_generation_graph] = lambda: graph
    try:
        assert generate(env).status_code == 503
    finally:
        app.dependency_overrides.pop(get_practice_generation_graph, None)
    assert env["stub"].prompts == []  # AI provider never called


@pytest.mark.parametrize(
    "payload",
    [
        {"user_id": "test-user-001", "topic": "SQL", "count": 0},
        {"user_id": "test-user-001", "topic": "SQL", "count": 6},
        {"user_id": "test-user-001", "topic": "SQL", "difficulty": "extreme"},
        {"user_id": "test-user-001", "topic": "   "},
        {"topic": "SQL"},  # missing user_id
    ],
)
def test_generate_validation_422(practice_env, payload):
    assert client.post("/api/practice/generate", json=payload).status_code == 422
    assert practice_env["questions"].documents == []


# ---------------------------------------------------------------- evaluation

def test_submit_mcq_correct_full_marks_reveals_answer(practice_env):
    env = practice_env
    question = generate_mcq(env)[0]

    response = submit(env, question["question_id"], "HAVING")
    assert response.status_code == 201
    data = response.json()
    assert data["is_correct"] is True
    assert data["marks_awarded"] == 2 and data["max_marks"] == 2
    assert data["correct_answer"] == "HAVING"
    assert "GROUP BY" in data["explanation"]  # revealed only after submit
    assert len(env["assessments"].documents) == 1
    assert env["assessments"].documents[0]["user_answer"] == "HAVING"


def test_submit_mcq_wrong_answer_zero_marks(practice_env):
    env = practice_env
    question = generate_mcq(env)[0]

    response = submit(env, question["question_id"], "WHERE")
    assert response.status_code == 201
    data = response.json()
    assert data["is_correct"] is False
    assert data["marks_awarded"] == 0 and data["max_marks"] == 2
    assert data["correct_answer"] == "HAVING"


def test_submit_mcq_answer_not_an_option_422(practice_env):
    env = practice_env
    question = generate_mcq(env)[0]

    assert submit(env, question["question_id"], "banana").status_code == 422
    assert env["assessments"].documents == []


def test_submit_short_answer_evaluation_marks_computed(practice_env):
    env = practice_env
    env["stub"].text = json.dumps({"questions": [SHORT_QUESTION]})
    question = generate(env, qtype="short_answer", count=1).json()["questions"][0]

    env["stub"].text = json.dumps(EVAL_JSON)  # AI provider judgement: 40%
    response = submit(env, question["question_id"], "An index makes searches faster.")
    assert response.status_code == 201
    data = response.json()
    assert data["marks_awarded"] == 2.0  # 40% of 5, computed on backend
    assert data["max_marks"] == 5
    assert data["is_correct"] is False  # below 60% pass threshold
    assert data["key_concepts_covered"] == ["faster lookups"]
    assert "sorted keys pointing to rows" in data["missing_points"]
    assert "book index" in data["correct_answer"]  # revealed after submit
    assert len(env["assessments"].documents) == 1


def test_submit_short_answer_ai_failure_saves_nothing(practice_env):
    env = practice_env
    env["stub"].text = json.dumps({"questions": [SHORT_QUESTION]})
    question = generate(env, qtype="short_answer", count=1).json()["questions"][0]

    env["stub"].error = OpenRouterRequestError("provider down")
    response = submit(env, question["question_id"], "some answer")
    assert response.status_code == 502
    assert env["assessments"].documents == []


def test_submit_missing_question_404(practice_env):
    assert submit(practice_env, "no-such-id", "HAVING").status_code == 404
    assert practice_env["assessments"].documents == []


def test_submit_other_users_question_404_isolated(practice_env):
    env = practice_env
    question = generate_mcq(env)[0]

    response = submit(env, question["question_id"], "HAVING", user_id="other-user")
    assert response.status_code == 404
    assert env["assessments"].documents == []


@pytest.mark.parametrize(
    "payload",
    [
        {"user_id": "test-user-001", "question_id": "x"},  # missing answer
        {"user_id": "test-user-001", "question_id": "x", "answer": "   "},
        {"user_id": "test-user-001", "answer": "hi"},  # missing question_id
    ],
)
def test_submit_validation_422(practice_env, payload):
    assert client.post("/api/practice/submit", json=payload).status_code == 422


# ------------------------------------------------------------------- history

def test_history_returns_attempts_newest_first_and_empty(practice_env):
    env = practice_env
    empty = client.get("/api/practice/new-user/history")
    assert empty.status_code == 200
    assert empty.json() == {"user_id": "new-user", "total_attempts": 0, "results": []}

    mcq = generate_mcq(env)[0]
    submit(env, mcq["question_id"], "HAVING")

    env["stub"].text = json.dumps({"questions": [SHORT_QUESTION]})
    short = generate(env, qtype="short_answer", count=1).json()["questions"][0]
    env["stub"].text = json.dumps(EVAL_JSON)
    submit(env, short["question_id"], "Indexes speed up searches.")

    response = client.get("/api/practice/test-user-001/history")
    assert response.status_code == 200
    data = response.json()
    assert data["total_attempts"] == 2
    assert data["results"][0]["question_id"] == short["question_id"]  # newest first
    assert data["results"][0]["marks_awarded"] == 2.0
    assert data["results"][1]["is_correct"] is True
    # History never leaks other users' attempts:
    other = client.get("/api/practice/other-user/history").json()
    assert other["total_attempts"] == 0


# ------------------------------------------------- resubmission (by design)

def test_resubmitting_same_question_creates_new_attempt(practice_env):
    """Intentional Phase 10 behaviour: there is NO idempotency guard.

    Every successful submit saves a new assessment_results document, so
    retrying the same question (wrong, then correct) is recorded as two
    attempts in history. The React UI blocks accidental in-session
    resubmits, but the API itself accepts each submission as a new attempt.
    """
    env = practice_env
    question = generate_mcq(env)[0]

    first = submit(env, question["question_id"], "WHERE")  # wrong first try
    second = submit(env, question["question_id"], "HAVING")  # retry, correct

    assert first.status_code == 201 and first.json()["is_correct"] is False
    assert second.status_code == 201 and second.json()["is_correct"] is True
    assert second.json()["marks_awarded"] == 2

    saved = env["assessments"].documents
    assert len(saved) == 2  # two records, one per submission — no dedupe
    assert [d["user_answer"] for d in saved] == ["WHERE", "HAVING"]
    assert all(d["question_id"] == question["question_id"] for d in saved)

    history = client.get("/api/practice/test-user-001/history").json()
    assert history["total_attempts"] == 2
    assert history["results"][0]["submitted_answer"] == "HAVING"  # newest first
