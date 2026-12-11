"""Agent chat route (Phase 7): POST /api/agent/chat.

Runs ONE turn of the LangGraph workflow for a student's message and
returns what the workflow decided. Conversations are NOT stored and
no memory is claimed in this phase — later phases add profile
retrieval, sessions and persistent memory around this same graph.

Error mapping (generic messages only, never internal details):
- student_goal still unclear -> 200 with a follow-up question (no AI call)
- AI provider not configured      -> 503
- AI provider failure         -> 502
"""

import logging

from fastapi import APIRouter, Depends, HTTPException

from app.agent.graph import agent_graph
from app.agent.state import initial_state
from app.api.routes.auth import get_current_user, require_matching_user
from app.schemas.agent import ChatRequest, ChatResponse

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/agent", tags=["Agent"])


def get_agent_graph():
    """FastAPI dependency. Tests override this with a stub-backed graph."""
    return agent_graph


@router.post(
    "/chat",
    response_model=ChatResponse,
    summary="Run one LangGraph agent turn for a student message",
)
def agent_chat(payload: ChatRequest, graph=Depends(get_agent_graph),
               current_user=Depends(get_current_user)):
    effective_user_id = require_matching_user(current_user, payload.user_id)
    state = initial_state(effective_user_id, payload.message)
    try:
        result = graph.invoke(state)
    except Exception as exc:  # unexpected workflow failure: stay generic
        logger.warning("Agent workflow failed (%s).", type(exc).__name__)
        raise HTTPException(
            status_code=502,
            detail="The AI service failed to process this message. Please try again.",
        )

    if result.get("error") == "ai_not_configured":
        raise HTTPException(
            status_code=503,
            detail="AI service is not configured. Set OPENROUTER_API_KEY or GEMINI_API_KEY (per AI_PROVIDER) in backend/.env on the server.",
        )
    if result.get("error") == "ai_failed":
        raise HTTPException(
            status_code=502,
            detail="The AI provider request failed. Please try again.",
        )

    return ChatResponse(
        detected_intent=result.get("detected_intent", ""),
        student_goal=result.get("student_goal", ""),
        needs_clarification=bool(result.get("needs_clarification", False)),
        follow_up_question=result.get("follow_up_question", ""),
        response=result.get("response", ""),
        next_action=result.get("next_action", ""),
    )
