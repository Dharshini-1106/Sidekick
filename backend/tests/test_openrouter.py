"""Phase 15 OpenRouter tests — mocked HTTP transport, NO real key/network.

Service tests inject an `httpx.MockTransport` into OpenRouterService.
Endpoint tests override the `get_ai_service` dependency with a
stub. A separate optional live test lives in test_openrouter_live.py
(skipped unless RUN_OPENROUTER_TESTS=1 and a real key is configured).
"Nothing saved after AI failure" behaviour for plan/assistant/practice
flows is covered by the existing feature suites (test_learning_plan,
test_assistant, test_practice) using stub AI services.
"""

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import (
    DEFAULT_OPENROUTER_MODEL,
    get_openrouter_model,
    is_free_openrouter_model,
    is_openrouter_configured,
)
from app.main import app
from app.services.ai_service import get_ai_service
from app.services.openrouter_service import (
    OpenRouterNotConfigured,
    OpenRouterRequestError,
    OpenRouterService,
)

client = TestClient(app)
FAKE_KEY = "fake-test-key-not-a-real-secret"
FREE_MODEL = "test/test-model:free"


# --------------------------------------------------------------- fake transport

def make_service(handler, **kwargs):
    kwargs.setdefault("api_key", FAKE_KEY)
    kwargs.setdefault("model", FREE_MODEL)
    transport = httpx.MockTransport(handler)
    return OpenRouterService(transport=transport, **kwargs)


def ok_handler(captured=None, text="Hello from fake AI provider"):
    def handler(request: httpx.Request) -> httpx.Response:
        if captured is not None:
            captured.append(request)
        return httpx.Response(
            200,
            json={"choices": [{"message": {"role": "assistant", "content": text}}]},
        )
    return handler


def status_handler(status, body=None):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json=body or {"error": {"message": "provider detail"}})
    return handler


# ------------------------------------------------------------------ config tests

def test_openrouter_config_defaults(monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("OPENROUTER_MODEL", raising=False)

    assert is_openrouter_configured() is False
    assert get_openrouter_model() == DEFAULT_OPENROUTER_MODEL
    assert is_free_openrouter_model() is True  # default must be a free model


def test_openrouter_placeholder_is_not_configured():
    assert is_openrouter_configured("your_openrouter_api_key_here") is False
    assert is_openrouter_configured("") is False
    assert is_openrouter_configured(FAKE_KEY) is True


def test_free_model_check():
    assert is_free_openrouter_model("google/gemma-4-31b-it:free") is True
    assert is_free_openrouter_model("some/paid-model") is False
    assert is_free_openrouter_model("openai/gpt-4o-mini") is False


# ----------------------------------------------------------------- service tests

def test_generate_success_returns_text_and_sends_free_model_request():
    captured = []
    service = make_service(ok_handler(captured), model=FREE_MODEL)

    result = service.generate("Say hello")

    assert result == "Hello from fake AI provider"
    assert len(captured) == 1
    request = captured[0]
    assert request.url.path == "/api/v1/chat/completions"
    assert request.headers["authorization"] == f"Bearer {FAKE_KEY}"
    assert request.headers["x-title"] == "PrepMate AI"
    import json as _json
    payload = _json.loads(request.content)
    assert payload["model"] == FREE_MODEL
    assert payload["messages"] == [{"role": "user", "content": "Say hello"}]


def test_generate_without_key_raises_not_configured_and_never_calls(monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    captured = []
    service = OpenRouterService(transport=httpx.MockTransport(ok_handler(captured)))

    with pytest.raises(OpenRouterNotConfigured):
        service.generate("hello")
    assert captured == []


def test_generate_paid_model_is_refused_without_calling():
    captured = []
    service = make_service(ok_handler(captured), model="openai/gpt-4o-mini")

    with pytest.raises(OpenRouterNotConfigured):
        service.generate("hello")
    assert captured == []  # never falls back to (or calls) a paid model


@pytest.mark.parametrize("status", [401, 403, 402, 429, 500, 503])
def test_generate_http_error_is_wrapped_without_leaking(status):
    body = {"error": {"message": f"provider exploded near key {FAKE_KEY}"}}
    service = make_service(status_handler(status, body))

    with pytest.raises(OpenRouterRequestError) as excinfo:
        service.generate("hello")

    assert excinfo.value.status_code == status
    assert FAKE_KEY not in str(excinfo.value)
    assert "provider exploded" not in str(excinfo.value)


def test_generate_timeout_is_wrapped():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.TimeoutException("timed out after 999s at secret-host", request=request)

    service = make_service(handler)

    with pytest.raises(OpenRouterRequestError) as excinfo:
        service.generate("hello")
    assert "999" not in str(excinfo.value)  # provider detail not forwarded
    assert "secret-host" not in str(excinfo.value)


def test_generate_connection_error_is_wrapped():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no route", request=request)

    service = make_service(handler)

    with pytest.raises(OpenRouterRequestError):
        service.generate("hello")


def test_generate_malformed_json_is_an_error():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="this is not json")

    service = make_service(handler)

    with pytest.raises(OpenRouterRequestError):
        service.generate("hello")


def test_generate_missing_choices_is_an_error():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"unexpected": True})

    service = make_service(handler)

    with pytest.raises(OpenRouterRequestError):
        service.generate("hello")


def test_generate_empty_response_is_an_error():
    service = make_service(ok_handler(text="   "))

    with pytest.raises(OpenRouterRequestError):
        service.generate("hello")


def test_generate_content_parts_are_joined():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": [
                {"type": "text", "text": "Hello "},
                {"type": "text", "text": "world"},
            ]}}]},
        )

    service = make_service(handler)

    assert service.generate("hello") == "Hello world"


# --------------------------------------------------------------- status probe tests

def models_handler(model_ids):
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/v1/models"
        return httpx.Response(200, json={"data": [{"id": m} for m in model_ids]})
    return handler


def test_check_status_reachable_when_model_listed():
    service = make_service(models_handler([FREE_MODEL, "other/model:free"]))

    assert service.check_status() == {
        "provider": "openrouter", "configured": True, "model": FREE_MODEL,
        "free_model": True, "reachable": True,
    }


def test_check_status_unreachable_when_model_absent():
    service = make_service(models_handler(["other/model:free"]))

    status = service.check_status()
    assert status["configured"] is True
    assert status["reachable"] is False  # key presence alone is not connectivity


def test_check_status_not_configured_makes_no_call(monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    captured = []
    service = OpenRouterService(transport=httpx.MockTransport(ok_handler(captured)))

    status = service.check_status()
    assert status["configured"] is False
    assert status["reachable"] is False
    assert captured == []


def test_check_status_paid_model_is_not_free_and_makes_no_call():
    captured = []
    service = make_service(ok_handler(captured), model="openai/gpt-4o-mini")

    status = service.check_status()
    assert status == {
        "provider": "openrouter", "configured": True, "model": "openai/gpt-4o-mini",
        "free_model": False, "reachable": False,
    }
    assert captured == []


def test_check_status_provider_down_is_unreachable_not_an_exception():
    service = make_service(status_handler(503))

    assert service.check_status()["reachable"] is False


# --------------------------------------------------------------- endpoint tests

class StubService:
    provider = "openrouter"
    api_key_env_var = "OPENROUTER_API_KEY"

    def __init__(self, text=None, error=None, model="stub-model:free", status=None):
        self.text = text
        self.error = error
        self.model = model
        self.status = status or {
            "provider": "openrouter", "configured": True, "model": model,
            "free_model": True, "reachable": True,
        }

    def generate(self, prompt):
        if self.error is not None:
            raise self.error
        return self.text

    def check_status(self):
        return self.status


@pytest.fixture
def stub_ai():
    """Install a stub OpenRouter service; clear the override after the test."""
    state = {"service": StubService(text="stub reply")}
    app.dependency_overrides[get_ai_service] = lambda: state["service"]
    yield state
    app.dependency_overrides.pop(get_ai_service, None)


def test_endpoint_success(stub_ai):
    response = client.post("/api/ai/generate", json={"prompt": "Say hello"})

    assert response.status_code == 200
    assert response.json() == {"success": True, "response": "stub reply", "model": "stub-model:free"}


def test_endpoint_missing_key_returns_clean_503(stub_ai):
    stub_ai["service"] = StubService(error=OpenRouterNotConfigured("no key"))

    response = client.post("/api/ai/generate", json={"prompt": "hello"})

    assert response.status_code == 503
    assert "OPENROUTER_API_KEY" in response.json()["detail"]  # generic guidance, not a value
    assert FAKE_KEY not in response.text


def test_endpoint_provider_error_returns_clean_502(stub_ai):
    stub_ai["service"] = StubService(error=OpenRouterRequestError("provider failed"))

    response = client.post("/api/ai/generate", json={"prompt": "hello"})

    assert response.status_code == 502
    assert "provider failed" not in response.text  # internal text not forwarded


def test_status_endpoint_returns_honest_fields_without_secrets(stub_ai):
    response = client.get("/api/ai/status")

    assert response.status_code == 200
    assert response.json() == {
        "provider": "openrouter", "configured": True, "model": "stub-model:free",
        "free_model": True, "reachable": True,
    }
    assert FAKE_KEY not in response.text


def test_status_endpoint_reports_unreachable_honestly(stub_ai):
    stub_ai["service"] = StubService(status={
        "provider": "openrouter", "configured": True, "model": "stub-model:free",
        "free_model": True, "reachable": False,
    })

    response = client.get("/api/ai/status")

    assert response.status_code == 200
    assert response.json()["reachable"] is False
    assert response.json()["configured"] is True


@pytest.mark.parametrize("payload", [{}, {"prompt": ""}, {"prompt": "   "}, {"prompt": "x" * 4001}])
def test_endpoint_invalid_prompt_returns_422(stub_ai, payload):
    response = client.post("/api/ai/generate", json=payload)

    assert response.status_code == 422
