"""Provider-agnostic AI exceptions (Phase 15 dual-provider support).

Both provider services (OpenRouter, Gemini) raise these so LangGraph
nodes and routes can catch one pair of types regardless of which
provider is active (AI_PROVIDER in backend/.env). Messages are always
generic: never the API key, the prompt, or raw provider error text.
"""


class AINotConfigured(Exception):
    """Raised when the active provider has no real API key configured."""


class AIRequestError(Exception):
    """Raised when the AI provider call fails (timeout, quota, 5xx...).

    `status_code` carries the provider HTTP status (when any) for
    server-side handling/logging only.
    """

    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code
