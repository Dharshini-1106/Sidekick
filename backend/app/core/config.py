"""Application settings for PrepMate AI backend.

Phase 3: plain constants plus a CORS helper.
Phase 4: adds MongoDB settings read from environment variables.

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
    "Phase 4 adds MongoDB (PyMongo) connectivity and database health status."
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
