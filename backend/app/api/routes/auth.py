"""Authentication routes + FastAPI dependency (register/login/me).

POST /api/auth/register   create account (bcrypt-hashed password), return token
POST /api/auth/login      verify credentials, return token (generic 401 on failure)
GET  /api/auth/me         current user from the verified bearer token

Protected user-specific routes depend on `get_current_user` and call
`require_matching_user` so the effective user_id always comes from the
verified token — a client-supplied user_id for another student yields
403. When AUTH_REQUIRED=false (test suite only, set in tests/conftest),
`get_current_user` returns None and routes keep using the supplied
user_id exactly as before. In production AUTH_REQUIRED is on by default.
No password, hash, or secret is ever returned.
"""

import logging

from fastapi import APIRouter, Depends, HTTPException, Request
from pymongo.errors import PyMongoError

from app.core.config import auth_required, get_access_token_expire_minutes
from app.db.mongodb import DatabaseConnectionError, mongo_manager
from app.schemas.auth import AuthUserResponse, LoginRequest, RegisterRequest, TokenResponse
from app.services.auth_service import (
    AuthNotConfigured,
    EmailAlreadyExists,
    InvalidTokenError,
    authenticate_user,
    create_access_token,
    decode_access_token,
    get_user_by_id,
    public_user,
    register_user,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


def _database_unavailable() -> HTTPException:
    return HTTPException(status_code=503, detail="Database is unavailable. Please try again later.")


def get_users_collection():
    """FastAPI dependency: the users collection, or None when MongoDB is
    down (callers turn that into a generic 503). Returning None (instead
    of raising in the getter) lets `get_current_user` skip the database
    entirely when auth is disabled for tests."""
    try:
        return mongo_manager.get_database()["users"]
    except DatabaseConnectionError:
        return None


def get_current_user(request: Request, users_collection=Depends(get_users_collection)):
    """Verified bearer-token user, or None when AUTH_REQUIRED=false.

    Returns {"user_id", "name", "email"}. Raises generic 401/503.
    """
    if not auth_required():
        return None
    if users_collection is None:
        raise _database_unavailable()
    authorization = request.headers.get("Authorization", "")
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise HTTPException(
            status_code=401,
            detail="Not authenticated. Please log in.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        payload = decode_access_token(token.strip())
    except AuthNotConfigured:
        raise HTTPException(
            status_code=503, detail="Authentication is not configured on the server."
        )
    except InvalidTokenError:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token. Please log in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    user_id = payload.get("sub", "")
    try:
        document = get_user_by_id(users_collection, user_id)
    except (DatabaseConnectionError, PyMongoError):
        raise _database_unavailable()
    if document is None:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token. Please log in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return public_user(document)


def require_matching_user(current_user: dict | None, supplied_user_id: str | None) -> str:
    """Effective user_id for a protected route.

    With auth on: the token's user_id wins; a supplied id for somebody
    else is a 403. With auth off (tests): the supplied id is used as-is.
    """
    if current_user is None:
        return supplied_user_id or ""
    token_user_id = current_user.get("user_id", "")
    if supplied_user_id and supplied_user_id != token_user_id:
        raise HTTPException(
            status_code=403,
            detail="This account does not have access to another student's data.",
        )
    return token_user_id


def _token_response(document: dict) -> TokenResponse:
    return TokenResponse(
        access_token=create_access_token(document),
        token_type="bearer",
        expires_in_minutes=get_access_token_expire_minutes(),
        user=AuthUserResponse(**public_user(document)),
    )


def _require_users_collection(users_collection):
    if users_collection is None:
        raise _database_unavailable()
    return users_collection


@router.post("/register", response_model=TokenResponse, status_code=201, summary="Register a new account")
def register(payload: RegisterRequest, users_collection=Depends(get_users_collection)):
    collection = _require_users_collection(users_collection)
    try:
        document = register_user(collection, payload.name, payload.email, payload.password)
        return _token_response(document)
    except EmailAlreadyExists:
        raise HTTPException(
            status_code=409,
            detail="An account with this email already exists. Please log in instead.",
        )
    except AuthNotConfigured:
        raise HTTPException(
            status_code=503, detail="Authentication is not configured on the server."
        )
    except (DatabaseConnectionError, PyMongoError):
        raise _database_unavailable()


@router.post("/login", response_model=TokenResponse, summary="Log in with email and password")
def login(payload: LoginRequest, users_collection=Depends(get_users_collection)):
    collection = _require_users_collection(users_collection)
    try:
        document = authenticate_user(collection, payload.email, payload.password)
        if document is None:
            # One generic message: never reveal whether the email exists.
            raise HTTPException(status_code=401, detail="Invalid email or password.")
        return _token_response(document)
    except HTTPException:
        raise
    except AuthNotConfigured:
        raise HTTPException(
            status_code=503, detail="Authentication is not configured on the server."
        )
    except (DatabaseConnectionError, PyMongoError):
        raise _database_unavailable()


@router.get("/me", response_model=AuthUserResponse, summary="Get the currently logged-in user")
def read_me(current_user=Depends(get_current_user)):
    if current_user is None:
        # Auth disabled (tests/dev): there is no token identity to report.
        raise HTTPException(status_code=401, detail="Not authenticated. Please log in.")
    return AuthUserResponse(**current_user)
