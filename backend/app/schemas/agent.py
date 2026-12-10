"""Agent chat request/response schemas (Phase 7)."""

from pydantic import BaseModel, Field, field_validator


class ChatRequest(BaseModel):
    """Input for POST /api/agent/chat."""

    user_id: str = Field(min_length=1, max_length=100)
    message: str = Field(min_length=1, max_length=2000)

    @field_validator("user_id", "message", mode="before")
    @classmethod
    def _trim(cls, value):
        return value.strip() if isinstance(value, str) else value


class ChatResponse(BaseModel):
    """Result of one agent turn. `error` is internal and never exposed."""

    detected_intent: str
    student_goal: str
    needs_clarification: bool
    follow_up_question: str
    response: str
    next_action: str
