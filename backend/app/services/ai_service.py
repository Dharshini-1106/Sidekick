"""AI provider factory + shared exceptions (dual-provider support).

`get_ai_service()` returns the service selected by AI_PROVIDER in
backend/.env: "gemini" -> GeminiService, otherwise OpenRouterService
(free models only). Both expose `.generate(prompt)`, `.model`,
`.provider`, `.api_key_env_var` and `.check_status()`, and raise the
shared AINotConfigured/AIRequestError exceptions — LangGraph nodes and
routes therefore never depend on a concrete provider. Constructing a
service makes no network calls (clients connect lazily).
"""

from app.core.config import get_ai_provider
from app.services.ai_exceptions import AINotConfigured, AIRequestError
from app.services.gemini_service import GeminiService
from app.services.openrouter_service import OpenRouterService

__all__ = [
    "AINotConfigured",
    "AIRequestError",
    "GeminiService",
    "OpenRouterService",
    "get_ai_service",
]


def get_ai_service():
    """FastAPI dependency / graph default: the configured AI provider."""
    if get_ai_provider() == "gemini":
        return GeminiService()
    return OpenRouterService()
