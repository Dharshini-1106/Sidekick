"""Authentication service: bcrypt password hashing + PyJWT bearer tokens.

Security rules kept here:
- Passwords are hashed with bcrypt (per-password salt); plain text is
  never stored or returned.
- Login failures are indistinguishable: unknown email and wrong password
  both return None (and both run a bcrypt comparison, so timing does not
  reveal whether the account exists).
- Tokens are HS256 JWTs signed with AUTH_SECRET_KEY from the backend
  environment, with iat/exp claims (default 24h). Decoding always
  verifies signature AND expiry.
"""

import base64
import hashlib
import logging
import uuid
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from pymongo.errors import DuplicateKeyError

from app.core.config import get_access_token_expire_minutes, get_auth_secret, is_auth_configured

logger = logging.getLogger(__name__)

TOKEN_ALGORITHM = "HS256"

# A real bcrypt hash of a random throwaway value, used only to spend the
# same comparison time for unknown emails during login (anti-enumeration).
_DUMMY_HASH = bcrypt.hashpw(b"prepmate-not-a-real-password", bcrypt.gensalt()).decode()


class AuthNotConfigured(Exception):
    """AUTH_SECRET_KEY missing/placeholder on the server."""


class InvalidTokenError(Exception):
    """Token malformed, bad signature, or expired."""


class EmailAlreadyExists(Exception):
    """Registration attempted with an email that is already registered."""


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def normalize_email(email: str) -> str:
    return (email or "").strip().lower()


def _password_bytes(password: str) -> bytes:
    """bcrypt only considers the first 72 bytes; pre-hash longer passwords
    (SHA-256 -> base64, 44 bytes) so every character still matters."""
    raw = (password or "").encode("utf-8")
    if len(raw) > 72:
        return base64.b64encode(hashlib.sha256(raw).digest())
    return raw


def hash_password(password: str) -> str:
    return bcrypt.hashpw(_password_bytes(password), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(_password_bytes(password), (password_hash or "").encode("utf-8"))
    except (ValueError, TypeError):
        return False


def public_user(document: dict) -> dict:
    """Student-safe user view (never includes the password hash)."""
    return {
        "user_id": document.get("user_id", ""),
        "name": document.get("name", ""),
        "email": document.get("email", ""),
    }


def register_user(users_collection, name: str, email: str, password: str) -> dict:
    """Create a login identity in `users`. Raises EmailAlreadyExists."""
    normalized = normalize_email(email)
    existing = users_collection.find_one({"email": normalized})
    if existing is not None:
        raise EmailAlreadyExists("An account with this email already exists.")
    document = {
        "user_id": uuid.uuid4().hex,
        "name": name.strip(),
        "email": normalized,
        "password_hash": hash_password(password),
        "created_at": now_utc(),
        "updated_at": now_utc(),
        "last_login_at": None,
    }
    try:
        users_collection.insert_one(document)
    except DuplicateKeyError as exc:
        # Unique email index (production MongoDB) caught a race.
        raise EmailAlreadyExists("An account with this email already exists.") from exc
    return document


def authenticate_user(users_collection, email: str, password: str) -> dict | None:
    """Return the user document on valid credentials, else None (generic)."""
    document = users_collection.find_one({"email": normalize_email(email)})
    if document is None:
        verify_password(password, _DUMMY_HASH)  # equalize timing
        return None
    if not verify_password(password, document.get("password_hash", "")):
        return None
    users_collection.update_one(
        {"user_id": document.get("user_id", "")},
        {"$set": {"last_login_at": now_utc()}},
    )
    return document


def get_user_by_id(users_collection, user_id: str) -> dict | None:
    if users_collection is None or not user_id:
        return None
    return users_collection.find_one({"user_id": user_id})


def create_access_token(user_document: dict) -> str:
    """Mint a signed JWT for this user. Raises AuthNotConfigured."""
    if not is_auth_configured():
        raise AuthNotConfigured("AUTH_SECRET_KEY is not configured on the server.")
    now = now_utc()
    expires = now + timedelta(minutes=get_access_token_expire_minutes())
    payload = {
        "sub": user_document.get("user_id", ""),
        "email": user_document.get("email", ""),
        "name": user_document.get("name", ""),
        "iat": int(now.timestamp()),
        "exp": int(expires.timestamp()),
    }
    return jwt.encode(payload, get_auth_secret(), algorithm=TOKEN_ALGORITHM)


def decode_access_token(token: str) -> dict:
    """Verify signature + expiry. Raises InvalidTokenError / AuthNotConfigured."""
    if not is_auth_configured():
        raise AuthNotConfigured("AUTH_SECRET_KEY is not configured on the server.")
    try:
        return jwt.decode(token, get_auth_secret(), algorithms=[TOKEN_ALGORITHM])
    except jwt.PyJWTError as exc:
        raise InvalidTokenError("Invalid or expired token.") from exc
