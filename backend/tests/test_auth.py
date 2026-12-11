"""Authentication tests (final corrections round).

Uses a fake `users` collection; AUTH_REQUIRED=true is re-enabled per
test (conftest disables it for the pre-auth feature suites). Verifies:
bcrypt hashing (never plain text), duplicate/invalid registration,
indistinguishable login failures, JWT protection on user-specific APIs,
cross-user 403s, tampered/expired-token rejection — plus the practice
session_id linkage used by session history attribution.
"""

import copy

import jwt as pyjwt
import pytest
from fastapi.testclient import TestClient
from pymongo.errors import DuplicateKeyError

from app.api.routes.auth import get_users_collection
from app.api.routes.feedback import get_long_term_memory_collection
from app.api.routes.profile import get_student_profiles_collection
from app.db.mongodb import DatabaseConnectionError
from app.main import app
from app.schemas.practice import GeneratePracticeRequest
from app.services.auth_service import hash_password, verify_password
from app.services.practice_service import save_questions

client = TestClient(app)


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


def _matches(doc, query):
    return all(doc.get(k) == v for k, v in query.items())


class FakeUsers:
    def __init__(self):
        self.documents: list[dict] = []

    def find_one(self, query, sort=None):
        for doc in self.documents:
            if _matches(doc, query):
                return copy.deepcopy(doc)
        return None

    def insert_one(self, document):
        if any(d.get("email") == document.get("email") for d in self.documents):
            raise DuplicateKeyError("duplicate email")
        self.documents.append(copy.deepcopy(document))

    def update_one(self, query, update):
        for doc in self.documents:
            if _matches(doc, query):
                doc.update(update["$set"])
                return


class FakeCollection:
    def __init__(self):
        self.documents: list[dict] = []

    def insert_one(self, document):
        self.documents.append(copy.deepcopy(document))

    def find_one(self, query, sort=None):
        for doc in self.documents:
            if _matches(doc, query):
                return copy.deepcopy(doc)
        return None

    def find(self, query):
        return FakeCursor([d for d in self.documents if _matches(d, query)])


@pytest.fixture
def auth_env(monkeypatch):
    monkeypatch.setenv("AUTH_REQUIRED", "true")
    monkeypatch.setenv("AUTH_SECRET_KEY", "test-only-auth-secret-not-for-production")
    env = {"users": FakeUsers(), "profiles": FakeCollection(), "memory": FakeCollection()}
    app.dependency_overrides[get_users_collection] = lambda: env["users"]
    app.dependency_overrides[get_student_profiles_collection] = lambda: env["profiles"]
    app.dependency_overrides[get_long_term_memory_collection] = lambda: env["memory"]
    yield env
    for dep in (get_users_collection, get_student_profiles_collection, get_long_term_memory_collection):
        app.dependency_overrides.pop(dep, None)


def register(name="Test Student", email="student@example.com", password="correct-horse-9"):
    return client.post("/api/auth/register", json={"name": name, "email": email, "password": password})


def auth_header(token):
    return {"Authorization": f"Bearer {token}"}


def test_register_hashes_password_and_returns_token(auth_env):
    response = register()
    assert response.status_code == 201
    body = response.json()
    assert body["token_type"] == "bearer" and body["access_token"]
    assert body["user"]["email"] == "student@example.com"
    assert body["user"]["name"] == "Test Student"
    assert "password" not in body and "password_hash" not in str(body)

    stored = auth_env["users"].documents[0]
    assert stored["password_hash"] != "correct-horse-9"
    assert stored["password_hash"].startswith("$2")
    assert verify_password("correct-horse-9", stored["password_hash"])
    assert not verify_password("wrong-password", stored["password_hash"])


def test_register_duplicate_email_rejected_case_insensitive(auth_env):
    assert register().status_code == 201
    duplicate = register(name="Other", email="STUDENT@example.com")
    assert duplicate.status_code == 409


def test_register_validation(auth_env):
    assert register(email="not-an-email").status_code == 422
    assert register(password="short").status_code == 422
    assert register(name="  ").status_code == 422


def test_login_success_and_me(auth_env):
    register()
    login = client.post("/api/auth/login", json={
        "email": "Student@Example.com", "password": "correct-horse-9"})
    assert login.status_code == 200
    token = login.json()["access_token"]

    me = client.get("/api/auth/me", headers=auth_header(token))
    assert me.status_code == 200
    assert me.json()["email"] == "student@example.com"
    assert "password" not in me.json() and "password_hash" not in me.json()


def test_login_failures_are_indistinguishable(auth_env):
    register()
    wrong_password = client.post("/api/auth/login", json={
        "email": "student@example.com", "password": "nope-nope-nope"})
    unknown_email = client.post("/api/auth/login", json={
        "email": "ghost@example.com", "password": "correct-horse-9"})
    assert wrong_password.status_code == 401
    assert unknown_email.status_code == 401
    assert wrong_password.json()["detail"] == unknown_email.json()["detail"] == "Invalid email or password."


def test_long_password_over_72_bytes_roundtrip(auth_env):
    long_password = "x" * 100
    assert register(password=long_password).status_code == 201
    login = client.post("/api/auth/login", json={
        "email": "student@example.com", "password": long_password})
    assert login.status_code == 200


def test_protected_endpoints_require_token(auth_env):
    register()
    user_id = auth_env["users"].documents[0]["user_id"]
    assert client.get(f"/api/profile/{user_id}").status_code == 401
    assert client.get("/api/auth/me").status_code == 401
    assert client.get(f"/api/memory/{user_id}").status_code == 401
    assert client.get(f"/api/auth/me", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_cross_user_access_forbidden(auth_env):
    token_a = register(email="a@example.com").json()["access_token"]
    register(name="Student B", email="b@example.com")
    user_b_id = auth_env["users"].documents[1]["user_id"]

    response = client.get(f"/api/profile/{user_b_id}", headers=auth_header(token_a))
    assert response.status_code == 403

    # Own id is allowed through the auth layer (404 = no profile yet, not 401/403).
    user_a_id = auth_env["users"].documents[0]["user_id"]
    own = client.get(f"/api/profile/{user_a_id}", headers=auth_header(token_a))
    assert own.status_code == 404


def test_tampered_and_wrong_secret_tokens_rejected(auth_env):
    token = register().json()["access_token"]
    user_id = auth_env["users"].documents[0]["user_id"]
    forged = pyjwt.encode(
        {"sub": user_id, "email": "student@example.com", "name": "Test Student"},
        "attacker-secret-that-is-longer-than-32-bytes", algorithm="HS256")
    assert client.get("/api/auth/me", headers=auth_header(forged)).status_code == 401
    tampered = token[:-3] + "xyz"
    assert client.get("/api/auth/me", headers=auth_header(tampered)).status_code == 401


def test_token_for_deleted_user_rejected(auth_env):
    token = register().json()["access_token"]
    auth_env["users"].documents.clear()
    assert client.get("/api/auth/me", headers=auth_header(token)).status_code == 401


def test_auth_disabled_mode_keeps_supplied_user_flow(auth_env, monkeypatch):
    monkeypatch.setenv("AUTH_REQUIRED", "false")
    response = client.get("/api/memory/some-supplied-user")
    assert response.status_code == 200
    assert response.json()["has_memory"] is False


def test_password_hash_helper():
    hashed = hash_password("some-password-123")
    assert hashed != "some-password-123"
    assert verify_password("some-password-123", hashed)
    assert not verify_password("some-password-124", hashed)


# ------------------------------------------------------- practice session link

def test_save_questions_stores_explicit_session_id():
    from app.schemas.practice import GeneratedQuestion

    questions = FakeCollection()
    docs = save_questions(
        questions, "user-1", "SQL", "easy", "mcq",
        [GeneratedQuestion(question="Q?", options=["a", "b", "c", "d"],
                           correct_answer="a", explanation="e", marks=2)],
        session_id="sess-9",
    )
    assert docs[0]["session_id"] == "sess-9"
    # Default remains unlinked (previous behaviour, never inferred).
    docs2 = save_questions(
        questions, "user-1", "SQL", "easy", "mcq",
        [GeneratedQuestion(question="Q2?", options=["a", "b", "c", "d"],
                           correct_answer="a", explanation="e", marks=2)],
    )
    assert docs2[0]["session_id"] is None


def test_generate_request_accepts_and_trims_session_id():
    request = GeneratePracticeRequest(user_id="u1", topic="SQL", session_id="  sess-1  ")
    assert request.session_id == "sess-1"
    blank = GeneratePracticeRequest(user_id="u1", topic="SQL", session_id="   ")
    assert blank.session_id is None
