"""AI generation request/response schemas (Phase 6 connectivity endpoint)."""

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
