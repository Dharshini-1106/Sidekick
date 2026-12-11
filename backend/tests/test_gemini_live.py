import os

import pytest

from app.core.config import is_gemini_configured
from app.services.gemini_service import GeminiService

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_GEMINI_TESTS") != "1" or not is_gemini_configured(),
    reason="Optional live test: set RUN_GEMINI_TESTS=1 and GEMINI_API_KEY in backend/.env",
)


def test_live_gemini_generates_a_response():
    service = GeminiService()
    text = service.generate("Reply with exactly: OK")

    assert isinstance(text, str)
    assert text.strip() != ""
