"""Gemini generation service — backend only (restored alongside OpenRouter).

Selected when AI_PROVIDER=gemini in backend/.env; otherwise the
OpenRouter service is used (see app.services.ai_service factory).
This is the ONLY place that talks to Google's Gemini API (official
`google-genai` SDK). Routes/nodes call `GeminiService.generate(prompt)`
and never see the API key. Error messages raised here are generic: they
never contain the API key, the prompt, or raw provider error text
(the original exception is chained for server-side logs only).

Model note: gemini-2.5-flash / gemini-2.0-flash now return 404
("no longer available to new users") — DEFAULT_GEMINI_MODEL in
app.core.config is a currently-available model (gemini-3.5-flash-lite,
verified live), overridable with GEMINI_MODEL in backend/.env.
"""

import logging

from google.genai import Client, types

from app.core.config import (
    get_gemini_api_key,
    get_gemini_model,
    get_gemini_timeout_ms,
    is_gemini_configured,
)
from app.services.ai_exceptions import AINotConfigured, AIRequestError

logger = logging.getLogger(__name__)

# Provider-specific aliases (same classes as the OpenRouter service's).
GeminiNotConfigured = AINotConfigured
GeminiRequestError = AIRequestError


def _default_client_factory(api_key: str) -> Client:
    return Client(
        api_key=api_key,
        http_options=types.HttpOptions(timeout=get_gemini_timeout_ms()),
    )


class GeminiService:
    """Thin, testable wrapper around the Gemini client.

    `client_factory` is injectable so unit tests can pass a fake client
    instead of making real network calls. The client is created lazily
    on first use and then reused.
    """

    provider = "gemini"
    api_key_env_var = "GEMINI_API_KEY"

    def __init__(self, api_key: str | None = None, model: str | None = None, client_factory=None):
        # None means "read from environment at call time" (tests can
        # monkeypatch env vars; production reads backend/.env values).
        self._api_key = api_key
        self._model = model
        self._client_factory = client_factory or _default_client_factory
        self._client = None

    @property
    def model(self) -> str:
        return self._model or get_gemini_model()

    def _get_client(self):
        api_key = self._api_key if self._api_key is not None else get_gemini_api_key()
        if not is_gemini_configured(api_key):
            raise GeminiNotConfigured("Gemini API key is not configured on the backend.")
        if self._client is None:
            try:
                self._client = self._client_factory(api_key)
            except Exception as exc:
                logger.warning("Could not create Gemini client (%s).", type(exc).__name__)
                raise GeminiRequestError("Could not initialise the AI service.") from exc
        return self._client

    def generate(self, prompt: str) -> str:
        """Send one prompt to Gemini and return the generated text."""
        client = self._get_client()
        try:
            response = client.models.generate_content(model=self.model, contents=prompt)
        except Exception as exc:
            # Log only the exception TYPE — provider messages are not forwarded.
            logger.warning("Gemini generate_content failed (%s).", type(exc).__name__)
            raise GeminiRequestError("The AI provider request failed. Please try again.") from exc

        text = (response.text or "").strip()
        if not text:
            raise GeminiRequestError("The AI provider returned an empty response.")
        return text

    def check_status(self) -> dict:
        """Best-effort probe (never raises): models list contains our model?

        `reachable` means the models endpoint answered and lists the
        configured model — it does NOT prove generation will succeed
        (a retired model can still be listed). No generation is done.
        """
        model = self.model
        free_model = "flash" in model.lower()  # Gemini free tier covers flash models
        try:
            client = self._get_client()
        except GeminiNotConfigured:
            return {
                "provider": self.provider, "configured": False, "model": model,
                "free_model": free_model, "reachable": False,
            }
        try:
            ids = set()
            for entry in client.models.list():
                name = getattr(entry, "name", "") or ""
                ids.add(name.removeprefix("models/"))
        except Exception as exc:
            logger.warning("Gemini status check failed (%s).", type(exc).__name__)
            return {
                "provider": self.provider, "configured": True, "model": model,
                "free_model": free_model, "reachable": False,
            }
        return {
            "provider": self.provider,
            "configured": True,
            "model": model,
            "free_model": free_model,
            "reachable": model in ids,
        }


def get_gemini_service() -> GeminiService:
    """FastAPI dependency (Gemini only). Prefer get_ai_service for routes."""
    return GeminiService()
