"""Feedback + memory routes (Phase 11).

POST /api/feedback                        save feedback, recompute preferences+memory
GET  /api/feedback/{user_id}?limit=20     recent feedback, newest first
GET  /api/memory/{user_id}                stored long-term memory (has_memory=False if none)
POST /api/memory/{user_id}/refresh        rebuild preferences+memory from stored feedback

Preference extraction is deterministic (services/memory_service.py) — no
AI provider call happens anywhere in this phase. Errors are generic:
503 database unavailable, 422 validation. No MongoDB `_id` is exposed.
"""

import logging

from fastapi import APIRouter, Depends, HTTPException, Query
from pymongo.errors import PyMongoError

from app.api.routes.auth import get_current_user, require_matching_user
from app.db.mongodb import DatabaseConnectionError, mongo_manager
from app.schemas.feedback import (
    FeedbackListResponse,
    FeedbackResponse,
    MemoryResponse,
    SubmitFeedbackRequest,
)
from app.services.memory_service import get_memory, list_feedback, refresh_memory, save_feedback

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Feedback & Memory"])


def _collection(name: str):
    try:
        return mongo_manager.get_database()[name]
    except DatabaseConnectionError:
        raise HTTPException(status_code=503, detail="Database is unavailable. Please try again later.")


def get_feedback_collection():
    return _collection("feedback")


def get_learning_preferences_collection():
    return _collection("learning_preferences")


def get_long_term_memory_collection():
    return _collection("long_term_memory")


def _to_feedback(document: dict) -> FeedbackResponse:
    return FeedbackResponse(
        feedback_id=document.get("feedback_id", ""),
        user_id=document.get("user_id", ""),
        session_id=document.get("session_id"),
        category=document.get("category", ""),
        rating=int(document.get("rating", 0)),
        comment=document.get("comment", ""),
        topic=document.get("topic", ""),
        difficulty_note=document.get("difficulty_note"),
        wants_more_practice=document.get("wants_more_practice"),
        created_at=document.get("created_at"),
    )


def _to_memory(user_id: str, document: dict | None) -> MemoryResponse:
    if document is None:
        return MemoryResponse(user_id=user_id, has_memory=False)
    return MemoryResponse(
        user_id=user_id,
        has_memory=True,
        summary=document.get("summary", ""),
        confirmed_preferences=list(document.get("confirmed_preferences") or []),
        difficult_topics=list(document.get("difficult_topics") or []),
        observations=list(document.get("observations") or []),
        feedback_count=int(document.get("feedback_count", 0)),
        last_feedback_at=document.get("last_feedback_at"),
        updated_at=document.get("updated_at"),
    )


@router.post(
    "/api/feedback",
    response_model=FeedbackResponse,
    status_code=201,
    summary="Submit feedback (also refreshes preferences + memory)",
)
def submit_feedback(
    payload: SubmitFeedbackRequest,
    feedback_collection=Depends(get_feedback_collection),
    preferences_collection=Depends(get_learning_preferences_collection),
    memory_collection=Depends(get_long_term_memory_collection),
    current_user=Depends(get_current_user),
):
    effective_user_id = require_matching_user(current_user, payload.user_id)
    payload_dict = payload.model_dump()
    payload_dict["user_id"] = effective_user_id
    try:
        document = save_feedback(feedback_collection, payload_dict)
        # Same single code path as manual refresh: replay all stored
        # feedback -> recompute preferences -> rebuild memory summary.
        refresh_memory(feedback_collection, preferences_collection, memory_collection, effective_user_id)
    except (DatabaseConnectionError, PyMongoError):
        raise HTTPException(status_code=503, detail="Database is unavailable. Please try again later.")
    return _to_feedback(document)


@router.get(
    "/api/feedback/{user_id}",
    response_model=FeedbackListResponse,
    summary="Get recent feedback for a student",
)
def read_feedback(
    user_id: str,
    limit: int = Query(default=20, ge=1, le=100),
    collection=Depends(get_feedback_collection),
    current_user=Depends(get_current_user),
):
    effective_user_id = require_matching_user(current_user, user_id)
    try:
        documents = list_feedback(collection, effective_user_id, limit=limit)
    except (DatabaseConnectionError, PyMongoError):
        raise HTTPException(status_code=503, detail="Database is unavailable. Please try again later.")
    return FeedbackListResponse(
        user_id=effective_user_id,
        count=len(documents),
        feedback=[_to_feedback(doc) for doc in documents],
    )


@router.get(
    "/api/memory/{user_id}",
    response_model=MemoryResponse,
    summary="Get the student's long-term learning memory",
)
def read_memory(user_id: str, collection=Depends(get_long_term_memory_collection),
                current_user=Depends(get_current_user)):
    effective_user_id = require_matching_user(current_user, user_id)
    try:
        document = get_memory(collection, effective_user_id)
    except (DatabaseConnectionError, PyMongoError):
        raise HTTPException(status_code=503, detail="Database is unavailable. Please try again later.")
    return _to_memory(effective_user_id, document)


@router.post(
    "/api/memory/{user_id}/refresh",
    response_model=MemoryResponse,
    summary="Rebuild preferences + memory from stored feedback",
)
def refresh_user_memory(
    user_id: str,
    feedback_collection=Depends(get_feedback_collection),
    preferences_collection=Depends(get_learning_preferences_collection),
    memory_collection=Depends(get_long_term_memory_collection),
    current_user=Depends(get_current_user),
):
    effective_user_id = require_matching_user(current_user, user_id)
    try:
        document = refresh_memory(feedback_collection, preferences_collection, memory_collection, effective_user_id)
    except (DatabaseConnectionError, PyMongoError):
        raise HTTPException(status_code=503, detail="Database is unavailable. Please try again later.")
    return _to_memory(effective_user_id, document)
