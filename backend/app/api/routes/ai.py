"""AI connectivity route (Phase 6): POST /api/ai/generate.

Purpose: prove the backend can reach Gemini with the configured key.
This is NOT the learning assistant — LangGraph teaching, memory and
plans arrive in later phases; the frontend does not call this yet.
Error responses are generic: no API key or provider details leak.
"""

from fastapi import APIRouter, Depends, HTTPException

from app.api.routes.auth import get_current_user
from app.schemas.ai import GenerateRequest, GenerateResponse
from app.services.gemini_service import (
    GeminiNotConfigured,
    GeminiRequestError,
    GeminiService,
    get_gemini_service,
)

router = APIRouter(prefix="/api/ai", tags=["AI"])


@router.post(
    "/generate",
    response_model=GenerateResponse,
    summary="Generate text with Gemini (connectivity test)",
)
def generate_text(
    payload: GenerateRequest,
    service: GeminiService = Depends(get_gemini_service),
    current_user=Depends(get_current_user),
):
    try:
        text = service.generate(payload.prompt)
    except GeminiNotConfigured:
        raise HTTPException(
            status_code=503,
            detail="AI service is not configured. Set GEMINI_API_KEY in backend/.env on the server.",
        )
    except GeminiRequestError:
        raise HTTPException(
            status_code=502,
            detail="The AI provider request failed. Please try again.",
        )
    return GenerateResponse(success=True, response=text, model=service.model)
