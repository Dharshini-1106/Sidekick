"""Make `app` importable when pytest is run from the backend folder.

pytest adds this tests/ folder to sys.path, not backend/ itself.
This small shim inserts backend/ so `from app.main import app` works
whether tests are launched from backend/ or from the repo root.
"""

import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Existing feature tests inject fake collections and act as a supplied
# user_id, so token auth is disabled centrally here. Auth tests
# (test_auth.py) re-enable AUTH_REQUIRED=true per-test via monkeypatch
# and exercise the real register/login/protection paths.
os.environ.setdefault("AUTH_REQUIRED", "false")
os.environ.setdefault("AUTH_SECRET_KEY", "test-only-auth-secret-not-for-production")
