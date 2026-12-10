"""Phase 3 backend tests.

TestClient acts like a tiny in-process browser: it calls our FastAPI app
directly (no real network server needed) and lets us assert on the
status code, JSON body, and CORS headers.
"""

from fastapi.testclient import TestClient

from app.core.config import APP_NAME, APP_VERSION, get_cors_origins
from app.main import app

client = TestClient(app)


def test_root_endpoint_returns_200():
    response = client.get("/")

    assert response.status_code == 200
    data = response.json()
    assert data["app"] == APP_NAME
    assert data["version"] == APP_VERSION
    assert "running" in data["message"].lower()


def test_health_endpoint_returns_200():
    response = client.get("/api/health")

    assert response.status_code == 200


def test_health_endpoint_returns_correct_fields():
    response = client.get("/api/health")

    assert response.json() == {
        "status": "healthy",
        "app": APP_NAME,
        "version": APP_VERSION,
    }


def test_cors_origins_include_frontend_dev_origins():
    origins = get_cors_origins()

    assert "http://localhost:5173" in origins
    assert "http://127.0.0.1:5173" in origins


def test_cors_header_allows_localhost_frontend():
    # A browser from the React dev server sends an Origin header.
    # FastAPI's CORS middleware must answer with that same origin allowed.
    response = client.get(
        "/api/health",
        headers={"Origin": "http://localhost:5173"},
    )

    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == "http://localhost:5173"


def test_docs_page_is_available():
    response = client.get("/docs")

    assert response.status_code == 200
