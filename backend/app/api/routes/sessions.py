"""Session history + comparison routes (Phase 13).

GET /api/sessions/{user_id}                              chronological enriched history (200 + empty list when none)
GET /api/sessions/{user_id}/compare?first=1&second=5     Session 1 vs Session 5 (missing sessions named, not invented)
GET /api/sessions/{user_id}/{session_number}             one session's detail (404 when absent for this user)

Read-only over existing collections (learning_sessions, messages,
feedback, assessment_results); all queries strictly scoped by user_id.
No AI provider call. DB failures -> generic 503; no `_id` is ever exposed.
"""

import logging

from fastapi import APIRouter, Depends, HTTPException, Query
from pymongo.errors import PyMongoError

from app.api.routes.auth import get_current_user, require_matching_user
from app.api.routes.feedback import get_feedback_collection
from app.api.routes.practice import get_assessment_results_collection
from app.db.mongodb import DatabaseConnectionError, mongo_manager
from app.schemas.session_history import (
    SessionComparisonResponse,
    SessionDetailResponse,
    SessionListResponse,
)
from app.services.session_history_service import (
    build_comparison,
    build_session_detail,
    find_session_document,
    build_sessions_for_user,
    load_user_assessments,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/sessions", tags=["Session History"])


def _collection(name: str):
    try:
        return mongo_manager.get_database()[name]
    except DatabaseConnectionError:
        raise HTTPException(status_code=503, detail="Database is unavailable. Please try again later.")


def get_learning_sessions_collection():
    return _collection("learning_sessions")


def get_messages_collection():
    return _collection("messages")


@router.get(
    "/{user_id}/compare",
    response_model=SessionComparisonResponse,
    summary="Compare two sessions of one student (default Session 1 vs Session 5)",
)
def read_session_comparison(
    user_id: str,
    first: int = Query(default=1, ge=1),
    second: int = Query(default=5, ge=1),
    sessions_collection=Depends(get_learning_sessions_collection),
    messages_collection=Depends(get_messages_collection),
    feedback_collection=Depends(get_feedback_collection),
    assessments_collection=Depends(get_assessment_results_collection),
    current_user=Depends(get_current_user),
):
    effective_user_id = require_matching_user(current_user, user_id)
    try:
        result = build_comparison(
            sessions_collection, messages_collection, feedback_collection,
            assessments_collection, effective_user_id, first, second,
        )
    except (DatabaseConnectionError, PyMongoError):
        raise HTTPException(status_code=503, detail="Database is unavailable. Please try again later.")
    return SessionComparisonResponse(**result)


@router.get(
    "/{user_id}",
    response_model=SessionListResponse,
    summary="List a student's sessions chronologically (with linked feedback/attempts)",
)
def read_session_history(
    user_id: str,
    sessions_collection=Depends(get_learning_sessions_collection),
    messages_collection=Depends(get_messages_collection),
    feedback_collection=Depends(get_feedback_collection),
    assessments_collection=Depends(get_assessment_results_collection),
    current_user=Depends(get_current_user),
):
    effective_user_id = require_matching_user(current_user, user_id)
    try:
        result = build_sessions_for_user(
            sessions_collection, messages_collection, feedback_collection,
            assessments_collection, effective_user_id,
        )
    except (DatabaseConnectionError, PyMongoError):
        raise HTTPException(status_code=503, detail="Database is unavailable. Please try again later.")
    return SessionListResponse(**result)


@router.get(
    "/{user_id}/{session_number}",
    response_model=SessionDetailResponse,
    summary="Get one session's detail for a student",
)
def read_session_detail(
    user_id: str,
    session_number: int,
    sessions_collection=Depends(get_learning_sessions_collection),
    messages_collection=Depends(get_messages_collection),
    feedback_collection=Depends(get_feedback_collection),
    assessments_collection=Depends(get_assessment_results_collection),
    current_user=Depends(get_current_user),
):
    effective_user_id = require_matching_user(current_user, user_id)
    try:
        document = find_session_document(sessions_collection, effective_user_id, session_number)
        if document is None:
            raise HTTPException(
                status_code=404, detail=f"Session {session_number} was not found for this user."
            )
        assessments = load_user_assessments(assessments_collection, effective_user_id)
        result = build_session_detail(document, messages_collection, feedback_collection, assessments)
    except HTTPException:
        raise
    except (DatabaseConnectionError, PyMongoError):
        raise HTTPException(status_code=503, detail="Database is unavailable. Please try again later.")
    return SessionDetailResponse(**result)
