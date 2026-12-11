import os

import pytest

from app.core.config import is_free_openrouter_model, is_openrouter_configured
from app.services.openrouter_service import OpenRouterService

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_OPENROUTER_TESTS") != "1"
    or not is_openrouter_configured()
    or not is_free_openrouter_model(),
    reason="Optional live test: set RUN_OPENROUTER_TESTS=1, OPENROUTER_API_KEY and a ':free' OPENROUTER_MODEL in backend/.env",
)


def test_live_openrouter_generates_a_response():
    service = OpenRouterService()
    text = service.generate("Reply with exactly: OK")

    assert isinstance(text, str)
    assert text.strip() != ""
