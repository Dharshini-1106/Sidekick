"""OPTIONAL live Gemini test (real network, real key).

Skipped during normal test runs. To run it yourself:
1. Put a real key in backend/.env:  GEMINI_API_KEY=<your key>
   (never paste it into chat, code, or GitHub) and optionally
   GEMINI_MODEL=<a currently-available model, e.g. gemini-3.5-flash-lite;
   gemini-2.5-flash/gemini-2.0-flash now return 404 for new users>
2. $env:RUN_GEMINI_TESTS = "1"
3. python -m pytest tests/test_gemini_live.py -v
"""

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
