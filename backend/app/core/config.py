"""Application settings for PrepMate AI backend.

Phase 3 keeps settings simple on purpose: plain constants plus one small
helper that reads an optional CORS_ORIGINS environment variable.
No secrets are read in this phase (MongoDB/Gemini arrive in Phases 4 and 6).
"""

import os

APP_NAME = "PrepMate AI API"
APP_DESCRIPTION = (
    "Backend for PrepMate AI – Personal Placement Preparation Sidekick. "
    "Phase 3 provides the foundation (root + health endpoints only)."
)
APP_VERSION = "1.0.0"

# The React dev server normally runs on port 5173. Browsers treat
# "localhost" and "127.0.0.1" as different origins, so allow both.
DEFAULT_CORS_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]


def get_cors_origins() -> list[str]:
    """Return allowed frontend origins.

    Default: the two local React dev-server origins above.
    Override locally with CORS_ORIGINS="http://localhost:5173,http://127.0.0.1:5173"
    (comma-separated) without changing code.
    """
    raw_value = os.getenv("CORS_ORIGINS", "")
    if not raw_value.strip():
        return list(DEFAULT_CORS_ORIGINS)
    return [origin.strip() for origin in raw_value.split(",") if origin.strip()]
