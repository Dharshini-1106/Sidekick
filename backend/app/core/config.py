"""Application settings for PrepMate AI backend.

Phase 3: plain constants plus a CORS helper.
Phase 4: adds MongoDB settings read from environment variables.
Phase 6: adds Gemini settings (API key + model), read the same way.

Secrets (like the MongoDB connection string) are NEVER written in code.
They come from the process environment or a local `.env` file that is
git-ignored: backend/.env is checked first, then the repo-root .env.
Copy the root `.env.example` to create one locally.
"""

import os
from pathlib import Path

from dotenv import load_dotenv

APP_NAME = "PrepMate AI API"
APP_DESCRIPTION = (
    "Backend for PrepMate AI – Personal Placement Preparation Sidekick. "
    "Phase 4 adds MongoDB (PyMongo) connectivity and database health status. "
    "Phase 6 adds Gemini generation via POST /api/ai/generate."
)
APP_VERSION = "1.0.0"

# The React dev server normally runs on port 5173. Browsers treat
# "localhost" and "127.0.0.1" as different origins, so allow both.
DEFAULT_CORS_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]

# Placeholder shipped in .env.example. Treated as "not configured yet"
# so a fresh clone never tries to connect with example text.
MONGODB_URI_PLACEHOLDER = "your_mongodb_connection_string"
DEFAULT_MONGODB_DB_NAME = "prepmate_db"

# Gemini placeholders/defaults (Phase 6). The placeholder value from
# .env.example counts as "not configured", exactly like MongoDB above.
GEMINI_API_KEY_PLACEHOLDER = "your_gemini_api_key_here"
DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"

# backend/ folder = parent of app/ (this file is app/core/config.py).
BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_DIR.parent


def _load_local_env_files() -> None:
    """Load backend/.env then root .env if present (never overrides real env vars)."""
    load_dotenv(BACKEND_DIR / ".env", override=False)
    load_dotenv(REPO_ROOT / ".env", override=False)


# Load once at import. This does NOT connect to MongoDB — it only reads files.
_load_local_env_files()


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


def get_mongodb_uri() -> str:
    """Return the MongoDB connection string from the environment (may be '')."""
    # Re-check local files values already loaded into os.environ at import.
    # Reading os.getenv each call keeps tests (monkeypatch.setenv) simple.
    return os.getenv("MONGODB_URI", "").strip()


def get_mongodb_db_name() -> str:
    """Return the database name, defaulting to prepmate_db."""
    return os.getenv("MONGODB_DB_NAME", DEFAULT_MONGODB_DB_NAME).strip() or DEFAULT_MONGODB_DB_NAME


def is_mongodb_configured(uri: str | None = None) -> bool:
    """True only when a real-looking connection string is present.

    Empty strings and the .env.example placeholder count as not configured.
    """
    value = get_mongodb_uri() if uri is None else uri.strip()
    return bool(value) and value != MONGODB_URI_PLACEHOLDER and value.startswith("mongodb")


def get_gemini_api_key() -> str:
    """Return the Gemini API key from the environment (may be ''). Backend only."""
    return os.getenv("GEMINI_API_KEY", "").strip()


def get_gemini_model() -> str:
    """Return the Gemini model name, defaulting to DEFAULT_GEMINI_MODEL."""
    return os.getenv("GEMINI_MODEL", "").strip() or DEFAULT_GEMINI_MODEL


def is_gemini_configured(api_key: str | None = None) -> bool:
    """True only when a real (non-placeholder) API key is present."""
    value = get_gemini_api_key() if api_key is None else api_key.strip()
    return bool(value) and value != GEMINI_API_KEY_PLACEHOLDER


# --------------------------------------------------------------------- auth

AUTH_SECRET_PLACEHOLDER = "change-me-to-a-long-random-secret"
DEFAULT_ACCESS_TOKEN_EXPIRE_MINUTES = 1440  # 24 hours


def get_auth_secret() -> str:
    """JWT signing secret from the environment (backend/.env only, never committed)."""
    return os.getenv("AUTH_SECRET_KEY", "").strip()


def is_auth_configured() -> bool:
    """True only with a real (non-placeholder) AUTH_SECRET_KEY."""
    secret = get_auth_secret()
    return bool(secret) and secret != AUTH_SECRET_PLACEHOLDER


def get_access_token_expire_minutes() -> int:
    """Token lifetime in minutes (ACCESS_TOKEN_EXPIRE_MINUTES, default 24h)."""
    try:
        minutes = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "") or DEFAULT_ACCESS_TOKEN_EXPIRE_MINUTES)
    except ValueError:
        return DEFAULT_ACCESS_TOKEN_EXPIRE_MINUTES
    return minutes if minutes > 0 else DEFAULT_ACCESS_TOKEN_EXPIRE_MINUTES


def auth_required() -> bool:
    """Authentication is ON unless AUTH_REQUIRED is explicitly false.

    Secure by default: unset/anything else means tokens are required.
    The test suite sets AUTH_REQUIRED=false centrally (conftest) because
    existing feature tests inject fake collections per user_id; auth
    tests re-enable it to verify real token enforcement.
    """
    return os.getenv("AUTH_REQUIRED", "").strip().lower() not in ("false", "0", "no")
