"""Learning assistant route (Phase 9).

POST /api/assistant/chat   one personalized tutor turn (LangGraph subgraph)

The turn loads the student's REAL MongoDB profile + latest learning plan,
detects intent/topic, and answers with the AI provider in the student's preferred
explanation style. Missing profile/plan is fine (continues with available
data); AI provider is never called for a clarification follow-up. User and
assistant messages are saved only after a successful generation (or a
follow-up), scoped by (user_id, session_id) — never across users/sessions.

Error mapping (generic, no internal details):
503 AI provider not configured / database unavailable, 502 AI provider failure or
invalid assistant response, 422 invalid input.
Practice generation, scoring, feedback, long-term memory and adaptation
are later phases — intentionally absent here.
"""

import logging

from fastapi import APIRouter, Depends, HTTPException

from app.agent.graph import build_assistant_graph
from app.api.routes.auth import get_current_user, require_matching_user
from app.schemas.assistant import AssistantChatRequest, AssistantChatResponse

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/assistant", tags=["Learning Assistant"])


def get_assistant_graph():
    """FastAPI dependency. Tests override with a fake-backed graph."""
    return build_assistant_graph()


def _raise_for_assistant_error(result: dict):
    """Translate assistant-graph error codes into clean HTTP responses."""
    error = result.get("error", "")
    if error == "database_unavailable":
        raise HTTPException(status_code=503, detail="Database is unavailable. Please try again later.")
    if error == "ai_not_configured":
        raise HTTPException(
            status_code=503,
            detail="AI service is not configured. Set OPENROUTER_API_KEY or GEMINI_API_KEY (per AI_PROVIDER) in backend/.env on the server.",
        )
    if error in ("ai_failed", "invalid_response"):
        raise HTTPException(
            status_code=502,
            detail="The AI could not generate a valid response. Please try again.",
        )


@router.post(
    "/chat",
    response_model=AssistantChatResponse,
    summary="Ask the personalized learning assistant",
)
def chat_with_assistant(payload: AssistantChatRequest, graph=Depends(get_assistant_graph),
                        current_user=Depends(get_current_user)):
    effective_user_id = require_matching_user(current_user, payload.user_id)
    state = {
        "user_id": effective_user_id,
        "session_id": payload.session_id or "",
        "user_message": payload.message,
        "profile": None,
        "learning_plan": None,
        "recent_messages": [],
        "learning_preferences": None,
        "memory": None,
        "adaptive_context": "",
        "adaptive_recommendations": None,
        "detected_intent": "",
        "detected_topic": "",
        "needs_clarification": False,
        "follow_up_question": "",
        "explanation_style_used": "",
        "relevant_learning_plan_topic": "",
        "prompt": "",
        "response": "",
        "next_suggested_action": "",
        "error": "",
    }
    try:
        result = graph.invoke(state)
    except Exception as exc:  # unexpected workflow failure: stay generic
        logger.warning("Assistant workflow failed (%s).", type(exc).__name__)
        raise HTTPException(
            status_code=502,
            detail="The AI could not generate a valid response. Please try again.",
        )
    _raise_for_assistant_error(result)
    return AssistantChatResponse(
        session_id=result.get("session_id", ""),
        detected_intent=result.get("detected_intent", ""),
        detected_topic=result.get("detected_topic", ""),
        response=result.get("response", ""),
        explanation_style_used=result.get("explanation_style_used", ""),
        relevant_learning_plan_topic=result.get("relevant_learning_plan_topic", ""),
        next_suggested_action=result.get("next_suggested_action", ""),
    )
