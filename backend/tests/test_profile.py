"""Phase 5 profile API tests — mocked collection, NO real MongoDB touched.

The routes get their collection through the `get_student_profiles_collection`
dependency. Here we override that dependency with an in-memory fake, keeping
the same tiny surface the service uses: find_one / insert_one / update_one.
"""

import copy

import pytest
from fastapi.testclient import TestClient

from app.api.routes.profile import get_student_profiles_collection
from app.db.mongodb import DatabaseConnectionError
from app.main import app

client = TestClient(app)

VALID_PAYLOAD = {
    "user_id": "test-user-001",
    "name": "Test Student",
    "college_name": "Test College",
    "degree_and_department": "B.Tech – CSE",
    "current_semester": 6,
    "expected_graduation_year": 2027,
    "cgpa": 8.5,
    "target_role": "Java Developer",
    "programming_languages": ["Java", "SQL"],
    "current_skills": ["HTML", "Java loops"],
    "difficult_topics": ["DSA"],
    "preparation_goals": ["Improve SQL"],
    "explanation_style": "simple",
    "learning_method": "examples",
    "study_time_minutes": 60,
}


class FakeProfileCollection:
    """Minimal in-memory stand-in for a PyMongo collection."""

    def __init__(self):
        self.documents: dict[str, dict] = {}

    def find_one(self, query):
        doc = self.documents.get(query["user_id"])
        return copy.deepcopy(doc) if doc else None

    def insert_one(self, document):
        self.documents[document["user_id"]] = copy.deepcopy(document)

    def update_one(self, query, update):
        doc = self.documents.get(query["user_id"])
        if doc:
            doc.update(update["$set"])


@pytest.fixture
def fake_collection():
    collection = FakeProfileCollection()
    app.dependency_overrides[get_student_profiles_collection] = lambda: collection
    yield collection
    app.dependency_overrides.pop(get_student_profiles_collection, None)


def test_create_profile_returns_201_and_is_saved(fake_collection):
    response = client.post("/api/profile", json=VALID_PAYLOAD)

    assert response.status_code == 201
    data = response.json()
    assert data["user_id"] == "test-user-001"
    assert data["name"] == "Test Student"
    assert data["target_role"] == "Java Developer"
    assert data["created_at"] == data["updated_at"]
    assert "_id" not in data
    # Actually stored in the (fake) collection:
    assert fake_collection.find_one({"user_id": "test-user-001"})["cgpa"] == 8.5


def test_create_profile_generates_user_id_when_omitted(fake_collection):
    payload = {k: v for k, v in VALID_PAYLOAD.items() if k != "user_id"}
    response = client.post("/api/profile", json=payload)

    assert response.status_code == 201
    assert response.json()["user_id"]  # non-empty generated id


def test_duplicate_profile_is_rejected_with_409(fake_collection):
    assert client.post("/api/profile", json=VALID_PAYLOAD).status_code == 201

    response = client.post("/api/profile", json=VALID_PAYLOAD)

    assert response.status_code == 409
    assert "already exists" in response.json()["detail"]


def test_get_profile_returns_saved_profile(fake_collection):
    client.post("/api/profile", json=VALID_PAYLOAD)

    response = client.get("/api/profile/test-user-001")

    assert response.status_code == 200
    assert response.json()["programming_languages"] == ["Java", "SQL"]


def test_get_missing_profile_returns_404(fake_collection):
    response = client.get("/api/profile/no-such-user")

    assert response.status_code == 404
    assert response.json()["detail"] == "Student profile not found."


def test_update_profile_changes_fields_and_timestamp(fake_collection):
    created = client.post("/api/profile", json=VALID_PAYLOAD).json()

    response = client.put(
        "/api/profile/test-user-001",
        json={"cgpa": 9.1, "explanation_style": "step-by-step", "difficult_topics": ["SQL JOINs"]},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["cgpa"] == 9.1
    assert data["explanation_style"] == "step-by-step"
    assert data["difficult_topics"] == ["SQL JOINs"]
    assert data["name"] == "Test Student"  # untouched fields preserved
    assert data["created_at"] == created["created_at"]
    assert data["updated_at"] >= created["updated_at"]


def test_update_missing_profile_returns_404(fake_collection):
    response = client.put("/api/profile/ghost", json={"cgpa": 7.0})

    assert response.status_code == 404


@pytest.mark.parametrize(
    "mutate",
    [
        lambda p: p.pop("name"),  # missing required field
        lambda p: p.update(name="   "),  # blank after trim -> too short
        lambda p: p.pop("target_role"),  # missing required field
        lambda p: p.update(cgpa=99),  # out of 0-10 range
        lambda p: p.update(current_semester=99),
        lambda p: p.update(expected_graduation_year=1900),
        lambda p: p.update(explanation_style="super-long"),  # not an allowed choice
        lambda p: p.update(learning_method="videos"),  # not an allowed choice
        lambda p: p.update(study_time_minutes=0),
    ],
)
def test_invalid_input_returns_422(fake_collection, mutate):
    payload = copy.deepcopy(VALID_PAYLOAD)
    mutate(payload)

    response = client.post("/api/profile", json=payload)

    assert response.status_code == 422
    assert fake_collection.documents == {}  # nothing was stored


def test_database_unavailable_returns_clean_503():
    def broken_dependency():
        raise DatabaseConnectionError("fake connection failure with secret-looking text")

    app.dependency_overrides[get_student_profiles_collection] = broken_dependency
    try:
        response = client.get("/api/profile/test-user-001")
    finally:
        app.dependency_overrides.pop(get_student_profiles_collection, None)

    assert response.status_code == 503
    assert response.json()["detail"] == "Database is unavailable. Please try again later."
    assert "secret" not in response.text
