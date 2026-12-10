"""Gemini generation service (Phase 6) — backend only.

This is the ONLY place that talks to Google's Gemini API (official
`google-genai` SDK). Routes call `GeminiService.generate(prompt)` and
never see the API key. Error messages raised here are generic on
purpose: they never contain the API key, the prompt, or raw provider
error text (the original exception is chained for server-side logs).
"""

import logging

from google.genai import Client, types

from app.core.config import get_gemini_api_key, get_gemini_model, is_gemini_configured

logger = logging.getLogger(__name__)

# Per-request timeout in milliseconds (30 seconds is plenty for a short
# connectivity-test prompt and prevents a hung call blocking a worker).
GENERATE_TIMEOUT_MS = 30_000


class GeminiNotConfigured(Exception):
    """Raised when no real GEMINI_API_KEY is set in the backend environment."""


class GeminiRequestError(Exception):
    """Raised when the Gemini API call fails (timeout, quota, bad model...)."""


def _default_client_factory(api_key: str) -> Client:
    return Client(
        api_key=api_key,
        http_options=types.HttpOptions(timeout=GENERATE_TIMEOUT_MS),
    )


class GeminiService:
    """Thin, testable wrapper around the Gemini client.

    `client_factory` is injectable so unit tests can pass a fake client
    instead of making real network calls. The client is created lazily
    on first use and then reused.
    """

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


def get_gemini_service() -> GeminiService:
    """FastAPI dependency. Tests override this with a stub service."""
    return GeminiService()
