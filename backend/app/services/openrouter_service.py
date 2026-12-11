"""OpenRouter generation service (Phase 15) — backend only.

This is the ONLY place that talks to the OpenRouter API. It uses the
OpenAI-compatible chat-completions endpoint directly over HTTP (httpx,
already a backend dependency) so no provider SDK is required: routes and
LangGraph nodes call `OpenRouterService.generate(prompt)` and never see
the API key.

Free models only: the configured model must carry OpenRouter's `:free`
suffix (see `is_free_openrouter_model` in app.core.config). A paid model
is rejected as misconfiguration — there is NO fallback to any paid model.

Error messages raised here are generic on purpose: they never contain
the API key, the prompt, or raw provider error text (the original
exception is chained for server-side logs, and only the HTTP status
code / exception type is logged).
"""

import logging

import httpx

from app.core.config import (
    OPENROUTER_BASE_URL,
    get_openrouter_api_key,
    get_openrouter_model,
    get_openrouter_timeout_seconds,
    is_free_openrouter_model,
    is_openrouter_configured,
)
from app.services.ai_exceptions import AINotConfigured, AIRequestError

logger = logging.getLogger(__name__)

APP_TITLE = "PrepMate AI"
STATUS_TIMEOUT_SECONDS = 15.0

# Provider-specific aliases (same classes the Gemini service raises), so
# nodes/routes can catch the shared AINotConfigured/AIRequestError types.
OpenRouterNotConfigured = AINotConfigured
OpenRouterRequestError = AIRequestError


def _content_to_text(content) -> str:
    """Extract plain text from a chat-completions `content` value.

    Providers normally return a string; some return a list of parts
    (e.g. [{"type": "text", "text": "..."}]). Anything else is unusable.
    """
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts = []
        for part in content:
            if isinstance(part, dict) and isinstance(part.get("text"), str):
                parts.append(part["text"])
            elif isinstance(part, str):
                parts.append(part)
        return "".join(parts).strip()
    return ""


class OpenRouterService:
    """Thin, testable wrapper around the OpenRouter HTTP API.

    `transport` is injectable so unit tests can pass an
    `httpx.MockTransport` instead of making real network calls. A fresh
    httpx client is created per call (cheap here, and avoids holding
    stale connections across restarts).
    """

    provider = "openrouter"
    api_key_env_var = "OPENROUTER_API_KEY"

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        timeout: float | None = None,
        transport: httpx.BaseTransport | None = None,
    ):
        # None means "read from environment at call time" (tests can
        # monkeypatch env vars; production reads backend/.env values).
        self._api_key = api_key
        self._model = model
        self._timeout = timeout
        self._transport = transport

    @property
    def model(self) -> str:
        return self._model or get_openrouter_model()

    def _resolve_api_key(self) -> str:
        api_key = self._api_key if self._api_key is not None else get_openrouter_api_key()
        if not is_openrouter_configured(api_key):
            raise OpenRouterNotConfigured(
                "OpenRouter API key is not configured on the backend."
            )
        return api_key

    def _resolve_timeout(self) -> float:
        return self._timeout if self._timeout is not None else get_openrouter_timeout_seconds()

    def _headers(self, api_key: str) -> dict:
        return {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "X-Title": APP_TITLE,
        }

    def _client(self, timeout: float) -> httpx.Client:
        return httpx.Client(
            base_url=OPENROUTER_BASE_URL,
            timeout=timeout,
            transport=self._transport,
        )

    def generate(self, prompt: str) -> str:
        """Send one prompt to the configured free model; return the text."""
        api_key = self._resolve_api_key()
        model = self.model
        if not is_free_openrouter_model(model):
            # Never fall back to a paid model — refuse and tell the
            # operator (via logs/server config) to set a :free model.
            logger.warning("Configured OpenRouter model is not a free model; refusing to call it.")
            raise OpenRouterNotConfigured(
                "Configured OpenRouter model is not a free model. "
                "Set OPENROUTER_MODEL to a ':free' model in backend/.env."
            )

        payload = {
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.7,
        }
        try:
            with self._client(self._resolve_timeout()) as client:
                response = client.post(
                    "/chat/completions", json=payload, headers=self._headers(api_key)
                )
        except httpx.TimeoutException as exc:
            logger.warning("OpenRouter request timed out (%s).", type(exc).__name__)
            raise OpenRouterRequestError("The AI provider request timed out. Please try again.") from exc
        except httpx.HTTPError as exc:
            logger.warning("OpenRouter request failed (%s).", type(exc).__name__)
            raise OpenRouterRequestError("The AI provider request failed. Please try again.") from exc

        if response.status_code != 200:
            status = response.status_code
            logger.warning("OpenRouter request failed with HTTP %s.", status)
            if status in (401, 403):
                message = "The AI provider rejected the configured credentials. Please try again later."
            elif status == 402:
                message = "The AI provider requires credits for this request. Please try again later."
            elif status == 429:
                message = "The AI provider is rate limited right now. Please try again shortly."
            elif 500 <= status < 600:
                message = "The AI provider is temporarily unavailable. Please try again."
            else:
                message = "The AI provider request failed. Please try again."
            raise OpenRouterRequestError(message, status_code=status)

        try:
            data = response.json()
        except ValueError as exc:
            logger.warning("OpenRouter returned a malformed response.")
            raise OpenRouterRequestError("The AI provider returned an invalid response.") from exc

        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            logger.warning("OpenRouter response had no usable message content.")
            raise OpenRouterRequestError("The AI provider returned an invalid response.") from exc

        text = _content_to_text(content)
        if not text:
            raise OpenRouterRequestError("The AI provider returned an empty response.")
        return text

    def check_status(self) -> dict:
        """Best-effort provider connectivity probe (never raises).

        Returns {"provider", "configured", "model", "free_model", "reachable"}.
        `reachable` is True only when the OpenRouter models endpoint
        answered 200 AND lists the configured free model — key presence
        alone never counts as connectivity proof. No generation is
        performed, so this costs no tokens/credits.
        """
        model = self.model
        free_model = is_free_openrouter_model(model)
        try:
            api_key = self._resolve_api_key()
        except OpenRouterNotConfigured:
            return {"provider": self.provider, "configured": False, "model": model, "free_model": free_model, "reachable": False}
        if not free_model:
            return {"provider": self.provider, "configured": True, "model": model, "free_model": False, "reachable": False}
        timeout = min(self._resolve_timeout(), STATUS_TIMEOUT_SECONDS)
        try:
            with self._client(timeout) as client:
                response = client.get("/models", headers=self._headers(api_key))
        except httpx.HTTPError as exc:
            logger.warning("OpenRouter status check failed (%s).", type(exc).__name__)
            return {"provider": self.provider, "configured": True, "model": model, "free_model": True, "reachable": False}
        if response.status_code != 200:
            logger.warning("OpenRouter status check returned HTTP %s.", response.status_code)
            return {"provider": self.provider, "configured": True, "model": model, "free_model": True, "reachable": False}
        try:
            models = response.json().get("data") or []
            ids = {entry.get("id") for entry in models if isinstance(entry, dict)}
        except (ValueError, AttributeError):
            return {"provider": self.provider, "configured": True, "model": model, "free_model": True, "reachable": False}
        return {
            "provider": self.provider,
            "configured": True,
            "model": model,
            "free_model": True,
            "reachable": model in ids,
        }


def get_openrouter_service() -> OpenRouterService:
    """FastAPI dependency. Tests override this with a stub service."""
    return OpenRouterService()
