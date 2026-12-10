"""Assistant request/response schemas (Phase 9)."""

from pydantic import BaseModel, Field, field_validator


class AssistantChatRequest(BaseModel):
    """Input for POST /api/assistant/chat."""

    user_id: str = Field(min_length=1, max_length=100)
    message: str = Field(min_length=1, max_length=2000)
    session_id: str | None = Field(default=None, max_length=100)

    @field_validator("user_id", "message", "session_id", mode="before")
    @classmethod
    def _trim(cls, value):
        if isinstance(value, str):
            trimmed = value.strip()
            return trimmed or None if trimmed == "" else trimmed
        return value


class AssistantChatResponse(BaseModel):
    """One assistant turn result (Phase 9)."""

    session_id: str
    detected_intent: str
    detected_topic: str
    response: str
    explanation_style_used: str
    relevant_learning_plan_topic: str
    next_suggested_action: str
