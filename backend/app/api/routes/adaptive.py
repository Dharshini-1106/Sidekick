"""Adaptive recommendation route (Phase 12).

GET /api/adaptive/{user_id}   recommendations from the student's real
stored feedback, preferences, memory and assessment attempts.

Deterministic only (services/adaptive_service.py) — no AI provider call, so
this works fully without AI billing. Insufficient history returns
`sufficient_data:false` with `recommended_difficulty:null` and an honest
explanation, never a guess. DB failures -> generic 503.
"""

import logging

from fastapi import APIRouter, Depends, HTTPException
from pymongo.errors import PyMongoError

from app.api.routes.auth import get_current_user, require_matching_user
from app.api.routes.feedback import (
    get_feedback_collection,
    get_learning_preferences_collection,
    get_long_term_memory_collection,
)
from app.api.routes.practice import get_assessment_results_collection
from app.db.mongodb import DatabaseConnectionError
from app.schemas.adaptive import AdaptiveRecommendationsResponse
from app.services.adaptive_service import build_recommendations_for_user

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/adaptive", tags=["Adaptive Learning"])


@router.get(
    "/{user_id}",
    response_model=AdaptiveRecommendationsResponse,
    summary="Get adaptive difficulty + topic recommendations",
)
def read_adaptive_recommendations(
    user_id: str,
    preferences_collection=Depends(get_learning_preferences_collection),
    memory_collection=Depends(get_long_term_memory_collection),
    assessments_collection=Depends(get_assessment_results_collection),
    feedback_collection=Depends(get_feedback_collection),
    current_user=Depends(get_current_user),
):
    effective_user_id = require_matching_user(current_user, user_id)
    try:
        result = build_recommendations_for_user(
            preferences_collection, memory_collection, assessments_collection, feedback_collection, effective_user_id
        )
    except (DatabaseConnectionError, PyMongoError):
        raise HTTPException(status_code=503, detail="Database is unavailable. Please try again later.")
    return AdaptiveRecommendationsResponse(**result)
