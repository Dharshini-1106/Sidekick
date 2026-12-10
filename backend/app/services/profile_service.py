"""Student profile database logic (Phase 5).

These plain functions talk to ONE collection: student_profiles.
Each function takes the collection object as its first argument, which
keeps the logic easy to test with a fake collection (no real MongoDB
needed in tests) and keeps the HTTP layer (routes) thin.

Rules enforced here:
- exactly one profile per user_id (the unique index also guarantees it),
- created_at is written once; updated_at changes on every update,
- nothing is ever deleted.
"""

import uuid
from datetime import datetime, timezone

from pymongo.errors import DuplicateKeyError

from app.schemas.student_profile import StudentProfileCreate, StudentProfileUpdate


class ProfileAlreadyExists(Exception):
    """Raised when a profile already exists for this user_id."""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def create_profile(collection, payload: StudentProfileCreate) -> dict:
    """Insert a new profile document and return it. Raises ProfileAlreadyExists."""
    user_id = (payload.user_id or "").strip() or uuid.uuid4().hex
    if collection.find_one({"user_id": user_id}) is not None:
        raise ProfileAlreadyExists(user_id)

    now = _now()
    document = payload.model_dump(exclude={"user_id"})
    document.update({"user_id": user_id, "created_at": now, "updated_at": now})
    try:
        collection.insert_one(document)
    except DuplicateKeyError as exc:  # race with the unique index
        raise ProfileAlreadyExists(user_id) from exc
    return document


def get_profile(collection, user_id: str) -> dict | None:
    """Return the stored profile dict, or None when it does not exist."""
    return collection.find_one({"user_id": user_id})


def update_profile(collection, user_id: str, payload: StudentProfileUpdate) -> dict | None:
    """Apply only the fields the caller sent; return updated profile or None."""
    if collection.find_one({"user_id": user_id}) is None:
        return None
    changes = payload.model_dump(exclude_unset=True)
    changes["updated_at"] = _now()
    collection.update_one({"user_id": user_id}, {"$set": changes})
    return collection.find_one({"user_id": user_id})
