"""Phase 6 Gemini tests — mocked client, NO real API key or network needed.

Service tests inject a fake client factory. Endpoint tests override the
`get_gemini_service` dependency with a stub. A separate optional live
test lives in test_gemini_live.py (skipped unless RUN_GEMINI_TESTS=1).
"""

import pytest
from fastapi.testclient import TestClient

from app.core.config import (
    DEFAULT_GEMINI_MODEL,
    get_gemini_model,
    is_gemini_configured,
)
from app.main import app
from app.services.gemini_service import (
    GeminiNotConfigured,
    GeminiRequestError,
    GeminiService,
    get_gemini_service,
)

client = TestClient(app)
FAKE_KEY = "fake-test-key-not-a-real-secret"


# ------------------------------------------------------------ fake SDK client

class FakeResponse:
    def __init__(self, text):
        self.text = text


class FakeModels:
    def __init__(self, text="Hello from fake Gemini", error=None):
        self.text = text
        self.error = error
        self.calls = []

    def generate_content(self, *, model, contents):
        self.calls.append({"model": model, "contents": contents})
        if self.error is not None:
            raise self.error
        return FakeResponse(self.text)


class FakeClient:
    def __init__(self, models):
        self.models = models


def make_service(models=None, **kwargs):
    """Build a GeminiService wired to a fake client; returns (service, models, seen_keys)."""
    models = models or FakeModels()
    seen_keys = []

    def factory(api_key):
        seen_keys.append(api_key)
        return FakeClient(models)

    service = GeminiService(client_factory=factory, **kwargs)
    return service, models, seen_keys


# --------------------------------------------------------------- config tests

def test_gemini_config_defaults(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_MODEL", raising=False)

    assert is_gemini_configured() is False
    assert get_gemini_model() == DEFAULT_GEMINI_MODEL


def test_gemini_config_placeholder_is_not_configured():
    assert is_gemini_configured("your_gemini_api_key_here") is False
    assert is_gemini_configured("") is False
    assert is_gemini_configured(FAKE_KEY) is True


# -------------------------------------------------------------- service tests

def test_generate_success_returns_text_and_uses_model():
    service, models, seen_keys = make_service(api_key=FAKE_KEY, model="test-model-1")

    result = service.generate("Say hello")

    assert result == "Hello from fake Gemini"
    assert models.calls == [{"model": "test-model-1", "contents": "Say hello"}]
    assert seen_keys == [FAKE_KEY]


def test_generate_without_key_raises_not_configured(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    factory_calls = []

    def factory(api_key):
        factory_calls.append(api_key)
        return FakeClient(FakeModels())

    service = GeminiService(client_factory=factory)

    with pytest.raises(GeminiNotConfigured):
        service.generate("hello")
    assert factory_calls == []  # client was never even created


def test_generate_api_error_is_wrapped_without_leaking_key():
    models = FakeModels(error=RuntimeError(f"provider exploded near key {FAKE_KEY}"))
    service, _, _ = make_service(models=models, api_key=FAKE_KEY, model="test-model-1")

    with pytest.raises(GeminiRequestError) as excinfo:
        service.generate("hello")

    assert FAKE_KEY not in str(excinfo.value)
    assert "provider exploded" not in str(excinfo.value)


def test_generate_empty_response_is_an_error():
    service, _, _ = make_service(models=FakeModels(text="  "), api_key=FAKE_KEY)

    with pytest.raises(GeminiRequestError):
        service.generate("hello")


def test_client_factory_failure_is_wrapped_without_leaking_key():
    def bad_factory(api_key):
        raise RuntimeError(f"bad init for {api_key}")

    service = GeminiService(api_key=FAKE_KEY, client_factory=bad_factory)

    with pytest.raises(GeminiRequestError) as excinfo:
        service.generate("hello")
    assert FAKE_KEY not in str(excinfo.value)


# ------------------------------------------------------------- endpoint tests

class StubService:
    def __init__(self, text=None, error=None, model="stub-model"):
        self.text = text
        self.error = error
        self.model = model

    def generate(self, prompt):
        if self.error is not None:
            raise self.error
        return self.text


@pytest.fixture
def stub_ai():
    """Install a stub Gemini service; clear the override after the test."""
    state = {"service": StubService(text="stub reply")}
    app.dependency_overrides[get_gemini_service] = lambda: state["service"]
    yield state
    app.dependency_overrides.pop(get_gemini_service, None)


def test_endpoint_success(stub_ai):
    response = client.post("/api/ai/generate", json={"prompt": "Say hello"})

    assert response.status_code == 200
    assert response.json() == {"success": True, "response": "stub reply", "model": "stub-model"}


def test_endpoint_missing_key_returns_clean_503(stub_ai):
    stub_ai["service"] = StubService(error=GeminiNotConfigured("no key"))

    response = client.post("/api/ai/generate", json={"prompt": "hello"})

    assert response.status_code == 503
    assert "GEMINI_API_KEY" in response.json()["detail"]  # generic guidance, not a value
    assert FAKE_KEY not in response.text


def test_endpoint_provider_error_returns_clean_502(stub_ai):
    stub_ai["service"] = StubService(error=GeminiRequestError("provider failed"))

    response = client.post("/api/ai/generate", json={"prompt": "hello"})

    assert response.status_code == 502
    assert "provider failed" not in response.text  # internal text not forwarded


@pytest.mark.parametrize("payload", [{}, {"prompt": ""}, {"prompt": "   "}, {"prompt": "x" * 4001}])
def test_endpoint_invalid_prompt_returns_422(stub_ai, payload):
    response = client.post("/api/ai/generate", json=payload)

    assert response.status_code == 422
