"""OPTIONAL live OpenRouter test (real network, real free-model key).

Skipped during normal test runs. To run it yourself:
1. Put a real key in backend/.env:  OPENROUTER_API_KEY=<your key>
   (never paste it into chat, code, or GitHub) and optionally
   OPENROUTER_MODEL=<a ':free' model id from https://openrouter.ai/models>
2. $env:RUN_OPENROUTER_TESTS = "1"
3. python -m pytest tests/test_openrouter_live.py -v
"""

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
