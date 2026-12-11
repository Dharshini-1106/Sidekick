"""Learning plan routes (Phase 8).

POST   /api/learning-plan/generate     generate + save a new plan (LangGraph subgraph)
GET    /api/learning-plan/{user_id}    latest saved plan
PUT    /api/learning-plan/{user_id}    approve / progress, or regenerate with a new duration

Generation reads the student's REAL MongoDB profile. Error mapping is
generic (no keys or internal details):
404 profile/plan not found (complete onboarding first), 400 duration
follow-up question, 502 AI failure/invalid AI output, 503 config/DB.
"""

import logging

from fastapi import APIRouter, Depends, HTTPException
from pymongo.errors import PyMongoError

from app.agent.graph import build_learning_plan_graph
from app.api.routes.auth import get_current_user, require_matching_user
from app.db.mongodb import DatabaseConnectionError, mongo_manager
from app.schemas.learning_plan import (
    GeneratePlanRequest,
    LearningPlanResponse,
    UpdatePlanRequest,
)
from app.services.learning_plan_service import (
    PlanNotFound,
    apply_plan_updates,
    require_latest_plan,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/learning-plan", tags=["Learning Plan"])


def get_learning_plan_graph():
    """FastAPI dependency. Tests override with a fake-backed graph."""
    return build_learning_plan_graph()


def get_student_profiles_collection():
    try:
        return mongo_manager.get_database()["student_profiles"]
    except DatabaseConnectionError:
        raise HTTPException(status_code=503, detail="Database is unavailable. Please try again later.")


def get_learning_plans_collection():
    try:
        return mongo_manager.get_database()["learning_plans"]
    except DatabaseConnectionError:
        raise HTTPException(status_code=503, detail="Database is unavailable. Please try again later.")


def _raise_for_plan_error(result: dict):
    """Translate plan-graph error codes into clean HTTP responses."""
    error = result.get("error", "")
    if error == "profile_not_found":
        raise HTTPException(
            status_code=404,
            detail="No student profile found. Please complete onboarding first at the Onboarding page.",
        )
    if error == "deadline_missing":
        raise HTTPException(status_code=400, detail=result.get("follow_up_question") or "Please provide your preparation duration in weeks.")
    if error == "ai_not_configured":
        raise HTTPException(
            status_code=503,
            detail="AI service is not configured. Set OPENROUTER_API_KEY or GEMINI_API_KEY (per AI_PROVIDER) in backend/.env on the server.",
        )
    if error in ("ai_failed", "invalid_ai_output"):
        raise HTTPException(
            status_code=502,
            detail="The AI could not generate a valid learning plan. Please try again.",
        )
    if error == "database_unavailable":
        raise HTTPException(status_code=503, detail="Database is unavailable. Please try again later.")


def _run_plan_graph(graph, user_id: str, duration_weeks):
    state = {
        "user_id": user_id,
        "duration_weeks": duration_weeks,
        "profile": None,
        "plan": None,
        "follow_up_question": "",
        "error": "",
    }
    try:
        result = graph.invoke(state)
    except Exception as exc:  # unexpected workflow failure: stay generic
        logger.warning("Learning plan workflow failed (%s).", type(exc).__name__)
        raise HTTPException(
            status_code=502,
            detail="The AI could not generate a valid learning plan. Please try again.",
        )
    _raise_for_plan_error(result)
    return result["plan"]


@router.post(
    "/generate",
    response_model=LearningPlanResponse,
    status_code=201,
    summary="Generate and save a personalized learning plan",
)
def generate_learning_plan(payload: GeneratePlanRequest, graph=Depends(get_learning_plan_graph),
                           current_user=Depends(get_current_user)):
    effective_user_id = require_matching_user(current_user, payload.user_id)
    plan = _run_plan_graph(graph, effective_user_id, payload.duration_weeks)
    return plan


@router.get(
    "/{user_id}",
    response_model=LearningPlanResponse,
    summary="Get the latest saved learning plan",
)
def read_learning_plan(user_id: str, collection=Depends(get_learning_plans_collection),
                       current_user=Depends(get_current_user)):
    effective_user_id = require_matching_user(current_user, user_id)
    try:
        return require_latest_plan(collection, effective_user_id)
    except PlanNotFound:
        raise HTTPException(
            status_code=404,
            detail="No learning plan found for this student yet. Generate one after completing onboarding.",
        )
    except (DatabaseConnectionError, PyMongoError):
        raise HTTPException(status_code=503, detail="Database is unavailable. Please try again later.")


@router.put(
    "/{user_id}",
    response_model=LearningPlanResponse,
    summary="Approve/update a plan, or regenerate with a new duration",
)
def update_learning_plan(
    user_id: str,
    payload: UpdatePlanRequest,
    graph=Depends(get_learning_plan_graph),
    collection=Depends(get_learning_plans_collection),
    current_user=Depends(get_current_user),
):
    effective_user_id = require_matching_user(current_user, user_id)
    try:
        # A new duration means regenerate (new draft plan via LangGraph).
        if payload.duration_weeks is not None:
            plan = _run_plan_graph(graph, effective_user_id, payload.duration_weeks)
        else:
            plan = require_latest_plan(collection, effective_user_id)

        changes = payload.model_dump(exclude_unset=True, exclude={"duration_weeks"})
        if changes:
            plan = apply_plan_updates(collection, effective_user_id, changes)
        return plan
    except PlanNotFound:
        raise HTTPException(
            status_code=404,
            detail="No learning plan found for this student yet. Generate one after completing onboarding.",
        )
    except (DatabaseConnectionError, PyMongoError):
        raise HTTPException(status_code=503, detail="Database is unavailable. Please try again later.")
