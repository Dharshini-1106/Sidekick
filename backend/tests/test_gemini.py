"""Gemini service + AI-provider factory tests — mocked client, no network.

Service tests inject a fake `google-genai` client factory. The factory
tests verify AI_PROVIDER selection (gemini vs openrouter default).
A separate optional live test lives in test_gemini_live.py (skipped
unless RUN_GEMINI_TESTS=1 and a real key is configured).
"Nothing saved after AI failure" for plan/assistant/practice flows is
covered by the feature suites using stub AI services.
"""

import pytest

from app.core.config import (
    DEFAULT_GEMINI_MODEL,
    get_ai_provider,
    get_gemini_model,
    is_gemini_configured,
)
from app.services.ai_service import get_ai_service
from app.services.gemini_service import (
    GeminiNotConfigured,
    GeminiRequestError,
    GeminiService,
)
from app.services.openrouter_service import OpenRouterService

FAKE_KEY = "fake-test-key-not-a-real-secret"


# ------------------------------------------------------------ fake SDK client

class FakeResponse:
    def __init__(self, text):
        self.text = text


class FakeModels:
    def __init__(self, text="Hello from fake Gemini", error=None, listed=None):
        self.text = text
        self.error = error
        self.listed = listed
        self.calls = []

    def generate_content(self, *, model, contents):
        self.calls.append({"model": model, "contents": contents})
        if self.error is not None:
            raise self.error
        return FakeResponse(self.text)

    def list(self):
        if self.error is not None:
            raise self.error
        return [type("M", (), {"name": name}) for name in (self.listed or [])]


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
    # gemini-2.5-flash is retired for new users (404) — default must differ
    assert DEFAULT_GEMINI_MODEL == "gemini-3.5-flash-lite"


def test_gemini_config_placeholder_is_not_configured():
    assert is_gemini_configured("your_gemini_api_key_here") is False
    assert is_gemini_configured("") is False
    assert is_gemini_configured(FAKE_KEY) is True


def test_ai_provider_selection(monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "gemini")
    assert get_ai_provider() == "gemini"
    monkeypatch.setenv("AI_PROVIDER", "openrouter")
    assert get_ai_provider() == "openrouter"
    monkeypatch.setenv("AI_PROVIDER", "something-else")
    assert get_ai_provider() == "openrouter"  # safe default, never paid Gemini
    monkeypatch.delenv("AI_PROVIDER", raising=False)
    assert get_ai_provider() == "openrouter"


def test_ai_service_factory_selects_provider(monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "gemini")
    service = get_ai_service()
    assert isinstance(service, GeminiService)
    assert service.provider == "gemini"
    assert service.api_key_env_var == "GEMINI_API_KEY"

    monkeypatch.setenv("AI_PROVIDER", "openrouter")
    service = get_ai_service()
    assert isinstance(service, OpenRouterService)
    assert service.provider == "openrouter"
    assert service.api_key_env_var == "OPENROUTER_API_KEY"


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


# --------------------------------------------------------------- status tests

def test_check_status_reachable_when_model_listed():
    service, _, _ = make_service(
        models=FakeModels(listed=["models/gemini-3.5-flash-lite"]),
        api_key=FAKE_KEY, model="gemini-3.5-flash-lite",
    )

    assert service.check_status() == {
        "provider": "gemini", "configured": True,
        "model": "gemini-3.5-flash-lite", "free_model": True, "reachable": True,
    }


def test_check_status_unreachable_when_model_absent():
    service, _, _ = make_service(
        models=FakeModels(listed=["models/some-other-model"]),
        api_key=FAKE_KEY, model="gemini-3.5-flash-lite",
    )

    status = service.check_status()
    assert status["configured"] is True
    assert status["reachable"] is False


def test_check_status_not_configured_makes_no_client_call(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    factory_calls = []

    def factory(api_key):
        factory_calls.append(api_key)
        return FakeClient(FakeModels())

    service = GeminiService(client_factory=factory)

    status = service.check_status()
    assert status["configured"] is False
    assert status["reachable"] is False
    assert status["provider"] == "gemini"
    assert factory_calls == []


def test_check_status_provider_error_is_unreachable_not_an_exception():
    service, _, _ = make_service(
        models=FakeModels(error=RuntimeError("down")), api_key=FAKE_KEY,
    )

    assert service.check_status()["reachable"] is False
