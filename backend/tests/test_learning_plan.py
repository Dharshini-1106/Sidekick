"""Phase 8 learning-plan tests — fake collections + stub AI provider, no real DB/key."""

import copy
import json

import pytest
from fastapi.testclient import TestClient

from app.agent.graph import build_learning_plan_graph
from app.api.routes.learning_plan import (
    get_learning_plan_graph,
    get_learning_plans_collection,
)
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

VALID_PLAN_JSON = {
    "title": "Java Developer Placement Plan",
    "overall_goal": "Become interview-ready as a Java Developer in 8 weeks.",
    "phases": [
        {
            "phase_number": 1,
            "name": "Core Java Strengthening",
            "weeks": "Week 1-3",
            "objective": "Master core Java and OOP basics.",
            "topics": ["OOP", "Collections"],
            "daily_tasks": ["Learn one OOP concept", "Write 5 small Java programs"],
            "practice_activities": ["Solve 20 beginner Java problems"],
            "milestone": "Explain OOP concepts without notes.",
        },
        {
            "phase_number": 2,
            "name": "DSA and SQL Focus",
            "weeks": "Week 4-8",
            "objective": "Improve DSA and SQL JOINs.",
            "topics": ["DSA", "SQL JOINs"],
            "daily_tasks": ["Solve 3 DSA problems"],
            "practice_activities": ["Write 10 JOIN queries"],
            "milestone": "Solve medium DSA problems in 30 minutes.",
        },
    ],
    "milestones": ["Finish core Java", "Complete DSA basics"],
}


class FakeProfileCollection:
    def __init__(self, profiles=()):
        self.documents = {p["user_id"]: copy.deepcopy(p) for p in profiles}

    def find_one(self, query, sort=None):
        doc = self.documents.get(query["user_id"])
        return copy.deepcopy(doc) if doc else None


class FakePlansCollection:
    def __init__(self):
        self.documents: list[dict] = []

    def insert_one(self, document):
        self.documents.append(copy.deepcopy(document))

    def find_one(self, query, sort=None):
        matches = [d for d in self.documents if d["user_id"] == query["user_id"]]
        if not matches:
            return None
        if sort:  # latest first
            matches.sort(key=lambda d: d["created_at"], reverse=True)
        result = copy.deepcopy(matches[0])
        if "plan_id" in query:
            for doc in matches:
                if doc["plan_id"] == query["plan_id"]:
                    return copy.deepcopy(doc)
            return None
        return result

    def update_one(self, query, update):
        for doc in self.documents:
            if doc["user_id"] == query["user_id"] and doc.get("plan_id") == query.get("plan_id"):
                doc.update(update["$set"])
                return


class StubAI:
    def __init__(self, text=None, error=None):
        self.text = text if text is not None else json.dumps(VALID_PLAN_JSON)
        self.error = error
        self.prompts: list[str] = []

    def generate(self, prompt: str) -> str:
        self.prompts.append(prompt)
        if self.error is not None:
            raise self.error
        return self.text


@pytest.fixture
def plan_env():
    """Wire fake collections + stub AI provider into the plan endpoints."""
    env = {
        "profiles": FakeProfileCollection(profiles=[PROFILE]),
        "plans": FakePlansCollection(),
        "stub": StubAI(),
    }
    graph = build_learning_plan_graph(
        ai_service=env["stub"],
        profile_collection_provider=lambda: env["profiles"],
        plans_collection_provider=lambda: env["plans"],
    )
    app.dependency_overrides[get_learning_plan_graph] = lambda: graph
    app.dependency_overrides[get_learning_plans_collection] = lambda: env["plans"]
    yield env
    app.dependency_overrides.pop(get_learning_plan_graph, None)
    app.dependency_overrides.pop(get_learning_plans_collection, None)


def generate(duration=8, user_id="test-user-001"):
    return client.post(
        "/api/learning-plan/generate",
        json={"user_id": user_id, "duration_weeks": duration},
    )


# ------------------------------------------------------------- generation

def test_generate_success_saves_validated_plan(plan_env):
    response = generate()

    assert response.status_code == 201
    data = response.json()
    assert data["title"] == "Java Developer Placement Plan"
    assert data["target_role"] == "Java Developer"  # from profile, authoritative
    assert data["daily_study_minutes"] == 90  # from profile, not AI text
    assert data["duration_weeks"] == 8
    assert data["status"] == "draft"
    assert data["progress_status"] == "not_started"
    assert len(data["phases"]) == 2
    assert data["phases"][1]["topics"] == ["DSA", "SQL JOINs"]
    assert "_id" not in data
    # Saved in the (fake) learning_plans collection:
    assert len(plan_env["plans"].documents) == 1
    # Prompt used the REAL profile facts:
    prompt = plan_env["stub"].prompts[0]
    assert "Java Developer" in prompt and "DSA" in prompt and "90 minutes" in prompt
    assert "step-by-step" in prompt and "coding" in prompt


def test_generate_missing_profile_returns_404_onboarding(plan_env):
    response = generate(user_id="ghost-user")

    assert response.status_code == 404
    assert "onboarding" in response.json()["detail"].lower()
    assert plan_env["stub"].prompts == []
    assert plan_env["plans"].documents == []


def test_generate_without_duration_asks_follow_up(plan_env):
    response = client.post(
        "/api/learning-plan/generate",
        json={"user_id": "test-user-001"},  # no duration_weeks
    )

    assert response.status_code == 400
    assert "how many weeks" in response.json()["detail"].lower()
    assert plan_env["stub"].prompts == []  # AI provider not called, nothing guessed
    assert plan_env["plans"].documents == []


def test_generate_ai_not_configured_returns_503(plan_env):
    plan_env["stub"].error = OpenRouterNotConfigured("no key")

    response = generate()

    assert response.status_code == 503
    assert plan_env["plans"].documents == []


def test_generate_ai_failure_returns_502(plan_env):
    plan_env["stub"].error = OpenRouterRequestError("provider down")

    response = generate()

    assert response.status_code == 502
    assert "provider down" not in response.text
    assert plan_env["plans"].documents == []


@pytest.mark.parametrize(
    "bad_text",
    [
        "This is not JSON at all",
        '{"title": "Missing everything else"}',
        '{"title":"T","overall_goal":"G","phases":[],"milestones":[]}',
        '{"title":"T","overall_goal":"G","phases":[{"phase_number":1,"name":"P","weeks":"Week 1","objective":"O","topics":[],"daily_tasks":["x"],"practice_activities":["y"],"milestone":"M"}]}',
    ],
)
def test_generate_invalid_ai_output_returns_502_and_saves_nothing(plan_env, bad_text):
    plan_env["stub"].text = bad_text

    response = generate()

    assert response.status_code == 502
    assert plan_env["plans"].documents == []


def test_generate_tolerates_markdown_fenced_json(plan_env):
    plan_env["stub"].text = "```json\n" + json.dumps(VALID_PLAN_JSON) + "\n```"

    assert generate().status_code == 201


@pytest.mark.parametrize(
    "payload",
    [
        {"duration_weeks": 8},  # missing user_id
        {"user_id": "test-user-001", "duration_weeks": 0},
        {"user_id": "test-user-001", "duration_weeks": 999},
        {"user_id": "   ", "duration_weeks": 8},
    ],
)
def test_generate_validation_returns_422(plan_env, payload):
    assert client.post("/api/learning-plan/generate", json=payload).status_code == 422


# --------------------------------------------------------------- get/update

def test_get_saved_plan_and_missing_plan(plan_env):
    assert client.get("/api/learning-plan/test-user-001").status_code == 404

    created = generate().json()
    response = client.get("/api/learning-plan/test-user-001")

    assert response.status_code == 200
    assert response.json()["plan_id"] == created["plan_id"]


def test_update_approve_and_progress(plan_env):
    created = generate().json()

    approved = client.put(
        "/api/learning-plan/test-user-001", json={"status": "approved"}
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "approved"
    assert approved.json()["created_at"] == created["created_at"]

    progress = client.put(
        "/api/learning-plan/test-user-001", json={"progress_status": "in_progress"}
    )
    assert progress.json()["progress_status"] == "in_progress"
    assert progress.json()["status"] == "approved"  # previous update preserved


def test_update_with_new_duration_regenerates(plan_env):
    first = generate(duration=8).json()
    plan_env["stub"].text = json.dumps(
        {**VALID_PLAN_JSON, "title": "New 4-Week Plan"}
    )

    response = client.put(
        "/api/learning-plan/test-user-001", json={"duration_weeks": 4}
    )

    assert response.status_code == 200
    data = response.json()
    assert data["title"] == "New 4-Week Plan"
    assert data["duration_weeks"] == 4
    assert data["status"] == "draft"  # regenerated plan needs approval again
    assert data["plan_id"] != first["plan_id"]
    # GET now returns the regenerated (latest) plan:
    assert client.get("/api/learning-plan/test-user-001").json()["plan_id"] == data["plan_id"]


def test_update_missing_plan_returns_404(plan_env):
    response = client.put(
        "/api/learning-plan/test-user-001", json={"status": "approved"}
    )

    assert response.status_code == 404


def test_update_validation_returns_422(plan_env):
    generate()
    response = client.put(
        "/api/learning-plan/test-user-001", json={"status": "published"}
    )

    assert response.status_code == 422
