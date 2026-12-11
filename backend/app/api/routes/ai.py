"""AI connectivity routes (Phase 15): POST /api/ai/generate, GET /api/ai/status.

The active provider is selected by AI_PROVIDER in backend/.env:
"gemini" -> Google Gemini (GEMINI_API_KEY/GEMINI_MODEL), otherwise
OpenRouter free models (OPENROUTER_API_KEY/OPENROUTER_MODEL).

Purpose of /generate: prove the backend can reach the configured
provider with its key. Purpose of /status: report provider, whether a
key is configured, whether the configured model is a free-tier model,
and whether the provider's models endpoint currently lists that model —
key presence alone is never reported as connectivity.
This is NOT the learning assistant; teaching flows live in LangGraph
behind /api/assistant, /api/learning-plan and /api/practice.
Error responses are generic: no API key or provider details leak.
"""

from fastapi import APIRouter, Depends, HTTPException

from app.api.routes.auth import get_current_user
from app.schemas.ai import AiStatusResponse, GenerateRequest, GenerateResponse
from app.services.ai_exceptions import AINotConfigured, AIRequestError
from app.services.ai_service import get_ai_service

router = APIRouter(prefix="/api/ai", tags=["AI"])


@router.post(
    "/generate",
    response_model=GenerateResponse,
    summary="Generate text with the configured AI provider (connectivity test)",
)
def generate_text(
    payload: GenerateRequest,
    service=Depends(get_ai_service),
    current_user=Depends(get_current_user),
):
    try:
        text = service.generate(payload.prompt)
    except AINotConfigured:
        key_var = getattr(service, "api_key_env_var", "OPENROUTER_API_KEY")
        raise HTTPException(
            status_code=503,
            detail=f"AI service is not configured. Set {key_var} in backend/.env on the server.",
        )
    except AIRequestError:
        raise HTTPException(
            status_code=502,
            detail="The AI provider request failed. Please try again.",
        )
    return GenerateResponse(success=True, response=text, model=service.model)


@router.get(
    "/status",
    response_model=AiStatusResponse,
    summary="Check AI provider configuration and model availability",
)
def ai_status(
    service=Depends(get_ai_service),
    current_user=Depends(get_current_user),
):
    """Report config + reachability without ever exposing the API key."""
    status = service.check_status()
    return AiStatusResponse(**status)
