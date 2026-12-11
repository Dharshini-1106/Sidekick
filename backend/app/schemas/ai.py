"""AI request/response schemas (Phase 15: OpenRouter connectivity endpoints)."""

from pydantic import BaseModel, Field, field_validator


class GenerateRequest(BaseModel):
    """Input for POST /api/ai/generate."""

    prompt: str = Field(min_length=1, max_length=4000)

    @field_validator("prompt", mode="before")
    @classmethod
    def _trim_prompt(cls, value):
        return value.strip() if isinstance(value, str) else value


class GenerateResponse(BaseModel):
    """Successful generation result (errors use FastAPI's detail format)."""

    success: bool = True
    response: str
    model: str


class AiStatusResponse(BaseModel):
    """GET /api/ai/status — honest provider signal, never any secret.

    `configured` only means a key is present. `reachable` is True only
    when the provider's models endpoint answered and lists the configured
    model; it is not a generation guarantee. `free_model` means the model
    is on a free tier for the active provider (OpenRouter `:free`;
    Gemini flash models).
    """

    provider: str = "openrouter"
    configured: bool
    model: str
    free_model: bool
    reachable: bool
