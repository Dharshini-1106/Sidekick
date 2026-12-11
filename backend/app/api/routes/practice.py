"""Practice routes (Phase 10).

POST /api/practice/generate        create + save questions (student-safe view)
POST /api/practice/submit          evaluate one answer, save the assessment
GET  /api/practice/{user_id}/history   newest-first attempts for this user

Security: generation responses contain NO correct answers or explanations —
those exist only in the backend documents and are revealed after a submit.
Error mapping (generic, no internal details):
404 question not found (or not owned by this user), 422 invalid submission/
validation, 502 AI provider failure or invalid AI output, 503 AI provider not
configured / database unavailable. Nothing is saved on 502/503 evaluation.
"""

import logging

from fastapi import APIRouter, Depends, HTTPException
from pymongo.errors import PyMongoError

from app.agent.graph import build_practice_evaluation_graph, build_practice_generation_graph
from app.api.routes.auth import get_current_user, require_matching_user
from app.db.mongodb import DatabaseConnectionError, mongo_manager
from app.schemas.practice import (
    GeneratePracticeRequest,
    GeneratePracticeResponse,
    PracticeEvaluationResponse,
    PracticeHistoryResponse,
    SubmitPracticeAnswerRequest,
)
from app.services.practice_service import get_history, student_view

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/practice", tags=["Practice"])


def get_practice_generation_graph():
    """FastAPI dependency. Tests override with a fake-backed graph."""
    return build_practice_generation_graph()


def get_practice_evaluation_graph():
    """FastAPI dependency. Tests override with a fake-backed graph."""
    return build_practice_evaluation_graph()


def get_assessment_results_collection():
    try:
        return mongo_manager.get_database()["assessment_results"]
    except DatabaseConnectionError:
        raise HTTPException(status_code=503, detail="Database is unavailable. Please try again later.")


def _raise_for_practice_error(result: dict):
    """Translate practice-graph error codes into clean HTTP responses."""
    error = result.get("error", "")
    if error == "question_not_found":
        raise HTTPException(status_code=404, detail="Practice question not found for this student.")
    if error == "invalid_submission":
        raise HTTPException(status_code=422, detail="Submitted answer is not one of the question options.")
    if error == "database_unavailable":
        raise HTTPException(status_code=503, detail="Database is unavailable. Please try again later.")
    if error == "ai_not_configured":
        raise HTTPException(
            status_code=503,
            detail="AI service is not configured. Set OPENROUTER_API_KEY or GEMINI_API_KEY (per AI_PROVIDER) in backend/.env on the server.",
        )
    if error in ("ai_failed", "invalid_ai_output"):
        raise HTTPException(
            status_code=502,
            detail="The AI could not complete this practice request. Please try again.",
        )


def _practice_state(**overrides):
    state = {
        "user_id": "",
        "session_id": "",
        "topic": "",
        "difficulty": "medium",
        "resolved_difficulty": "",
        "difficulty_selection": "manual",
        "difficulty_reason": "",
        "adaptive_recommendations": None,
        "question_type": "mcq",
        "count": 3,
        "profile": None,
        "learning_plan": None,
        "questions": [],
        "question_id": "",
        "answer": "",
        "question": None,
        "result": None,
        "error": "",
    }
    state.update(overrides)
    return state


def _invoke(graph, state, failure_detail: str) -> dict:
    try:
        result = graph.invoke(state)
    except Exception as exc:  # unexpected workflow failure: stay generic
        logger.warning("Practice workflow failed (%s).", type(exc).__name__)
        raise HTTPException(status_code=502, detail=failure_detail)
    _raise_for_practice_error(result)
    return result


@router.post(
    "/generate",
    response_model=GeneratePracticeResponse,
    status_code=201,
    summary="Generate and save practice questions",
)
def generate_practice(payload: GeneratePracticeRequest, graph=Depends(get_practice_generation_graph),
                      current_user=Depends(get_current_user)):
    effective_user_id = require_matching_user(current_user, payload.user_id)
    result = _invoke(
        graph,
        _practice_state(
            user_id=effective_user_id,
            session_id=payload.session_id or "",
            topic=payload.topic,
            difficulty=payload.difficulty,
            question_type=payload.question_type,
            count=payload.count,
        ),
        "The AI could not generate valid practice questions. Please try again.",
    )
    return GeneratePracticeResponse(
        user_id=effective_user_id,
        topic=payload.topic,
        # Phase 12: report the RESOLVED difficulty actually used (manual
        # choice, or adaptive recommendation / Medium fallback) + why.
        difficulty=result.get("resolved_difficulty") or payload.difficulty,
        question_type=payload.question_type,
        questions=[student_view(doc) for doc in result.get("questions") or []],
        difficulty_selection=result.get("difficulty_selection") or "manual",
        difficulty_reason=result.get("difficulty_reason") or "",
    )


@router.post(
    "/submit",
    response_model=PracticeEvaluationResponse,
    status_code=201,
    summary="Submit an answer and get verified evaluation",
)
def submit_practice_answer(payload: SubmitPracticeAnswerRequest, graph=Depends(get_practice_evaluation_graph),
                           current_user=Depends(get_current_user)):
    effective_user_id = require_matching_user(current_user, payload.user_id)
    result = _invoke(
        graph,
        _practice_state(
            user_id=effective_user_id,
            question_id=payload.question_id,
            answer=payload.answer,
        ),
        "The AI could not evaluate this answer. Please try again.",
    )
    document = (result.get("result") or {}).get("saved_document") or {}
    return PracticeEvaluationResponse(
        user_id=effective_user_id,
        question_id=document.get("question_id", payload.question_id),
        topic=document.get("topic", ""),
        difficulty=document.get("difficulty", ""),
        question_type=document.get("question_type", ""),
        submitted_answer=document.get("user_answer", payload.answer),
        is_correct=bool(document.get("is_correct", False)),
        marks_awarded=float(document.get("marks_awarded", 0)),
        max_marks=float(document.get("max_marks", 0)),
        feedback=document.get("feedback", ""),
        correct_answer=document.get("correct_answer", ""),
        explanation=document.get("explanation", ""),
        key_concepts_covered=list(document.get("key_concepts_covered") or []),
        missing_points=list(document.get("missing_points") or []),
    )


@router.get(
    "/{user_id}/history",
    response_model=PracticeHistoryResponse,
    summary="Get this student's recent practice attempts",
)
def read_practice_history(user_id: str, collection=Depends(get_assessment_results_collection),
                          current_user=Depends(get_current_user)):
    effective_user_id = require_matching_user(current_user, user_id)
    try:
        documents = get_history(collection, effective_user_id)
    except (DatabaseConnectionError, PyMongoError):
        raise HTTPException(status_code=503, detail="Database is unavailable. Please try again later.")
    return PracticeHistoryResponse(
        user_id=effective_user_id,
        total_attempts=len(documents),
        results=[
            {
                "question_id": doc.get("question_id", ""),
                "topic": doc.get("topic", ""),
                "difficulty": doc.get("difficulty", ""),
                "question_type": doc.get("question_type", ""),
                "submitted_answer": doc.get("user_answer", ""),
                "is_correct": bool(doc.get("is_correct", False)),
                "marks_awarded": float(doc.get("marks_awarded", 0)),
                "max_marks": float(doc.get("max_marks", 0)),
                "feedback": doc.get("feedback", ""),
            }
            for doc in documents
        ],
    )
