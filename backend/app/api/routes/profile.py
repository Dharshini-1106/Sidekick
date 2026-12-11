"""Student profile routes (Phase 5): POST/GET/PUT /api/profile...

Protected by bearer-token auth (see routes/auth.py): the effective
user_id comes from the verified token, never from another client.
With AUTH_REQUIRED=false (tests) the supplied user_id is used as before.
Responses never expose MongoDB internals (_id), credentials, or raw
database errors.
"""

from fastapi import APIRouter, Depends, HTTPException
from pymongo.errors import PyMongoError

from app.api.routes.auth import get_current_user, require_matching_user

from app.db.mongodb import DatabaseConnectionError, mongo_manager
from app.schemas.student_profile import (
    StudentProfileCreate,
    StudentProfileResponse,
    StudentProfileUpdate,
)
from app.services.profile_service import (
    ProfileAlreadyExists,
    create_profile,
    get_profile,
    update_profile,
)

router = APIRouter(prefix="/api", tags=["Profile"])


def get_student_profiles_collection():
    """FastAPI dependency: the student_profiles collection.

    Tests replace this dependency with a fake collection, so unit tests
    never touch the real database. When MongoDB is not connected this
    raises a clean HTTP 503 right here (dependency resolution happens
    before the route body, so the route's own try/except cannot catch it).
    """
    try:
        return mongo_manager.get_database()["student_profiles"]
    except DatabaseConnectionError:
        raise _database_unavailable()


def _database_unavailable() -> HTTPException:
    # Generic message only — internal details stay in server logs.
    return HTTPException(status_code=503, detail="Database is unavailable. Please try again later.")


@router.post(
    "/profile",
    response_model=StudentProfileResponse,
    status_code=201,
    summary="Create a student profile",
)
def create_student_profile(
    payload: StudentProfileCreate,
    collection=Depends(get_student_profiles_collection),
    current_user=Depends(get_current_user),
):
    # Auth on: profile is bound to the token user (supplied id must match).
    effective_user_id = require_matching_user(current_user, payload.user_id)
    if effective_user_id:
        payload.user_id = effective_user_id
    try:
        document = create_profile(collection, payload)
    except ProfileAlreadyExists:
        raise HTTPException(
            status_code=409,
            detail="A profile already exists for this user. Use PUT /api/profile/{user_id} to update it.",
        )
    except (DatabaseConnectionError, PyMongoError):
        raise _database_unavailable()
    return document


@router.get(
    "/profile/{user_id}",
    response_model=StudentProfileResponse,
    summary="Get a student profile",
)
def read_student_profile(user_id: str, collection=Depends(get_student_profiles_collection),
                         current_user=Depends(get_current_user)):
    effective_user_id = require_matching_user(current_user, user_id)
    try:
        document = get_profile(collection, effective_user_id)
    except (DatabaseConnectionError, PyMongoError):
        raise _database_unavailable()
    if document is None:
        raise HTTPException(status_code=404, detail="Student profile not found.")
    return document


@router.put(
    "/profile/{user_id}",
    response_model=StudentProfileResponse,
    summary="Update a student profile",
)
def replace_student_profile(
    user_id: str,
    payload: StudentProfileUpdate,
    collection=Depends(get_student_profiles_collection),
    current_user=Depends(get_current_user),
):
    effective_user_id = require_matching_user(current_user, user_id)
    try:
        document = update_profile(collection, effective_user_id, payload)
    except (DatabaseConnectionError, PyMongoError):
        raise _database_unavailable()
    if document is None:
        raise HTTPException(status_code=404, detail="Student profile not found.")
    return document
