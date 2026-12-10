"""Feedback + learning-memory schemas (Phase 11).

Feedback is submitted in four categories with a 1-5 rating. Everything
else (comment, topic, session, difficulty note, more-practice flag) is
optional. Memory responses never expose MongoDB `_id` values; confirmed
preferences are human-readable labels derived by deterministic rules in
services/memory_service.py (no AI involved in Phase 11).
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

FeedbackCategory = Literal[
    "explanation", "practice_difficulty", "practice_evaluation", "overall_experience"
]
DifficultyNote = Literal["too_easy", "just_right", "too_hard"]


def _trim(value):
    """Trim strings; blank becomes None (rejected for required fields)."""
    if isinstance(value, str):
        trimmed = value.strip()
        return trimmed or None if trimmed == "" else trimmed
    return value


# --------------------------------------------------------------------- requests

class SubmitFeedbackRequest(BaseModel):
    """Input for POST /api/feedback."""

    user_id: str = Field(min_length=1, max_length=100)
    category: FeedbackCategory
    rating: int = Field(ge=1, le=5)
    comment: str = Field(default="", max_length=1000)
    topic: str = Field(default="", max_length=100)
    session_id: str | None = Field(default=None, max_length=100)
    difficulty_note: DifficultyNote | None = None
    wants_more_practice: bool | None = None

    @field_validator("user_id", "comment", "topic", "session_id", mode="before")
    @classmethod
    def _trim_fields(cls, value):
        trimmed = _trim(value)
        # Optional text fields may legitimately be empty strings.
        if value is not None and trimmed is None and isinstance(value, str):
            return ""
        return trimmed


# --------------------------------------------------------------------- responses

class FeedbackResponse(BaseModel):
    feedback_id: str
    user_id: str
    session_id: str | None = None
    category: str
    rating: int
    comment: str = ""
    topic: str = ""
    difficulty_note: str | None = None
    wants_more_practice: bool | None = None
    created_at: datetime


class FeedbackListResponse(BaseModel):
    user_id: str
    count: int
    feedback: list[FeedbackResponse]


class MemoryResponse(BaseModel):
    """The student's long-term memory (has_memory=False when none saved yet)."""

    user_id: str
    has_memory: bool = False
    summary: str = ""
    confirmed_preferences: list[str] = []
    difficult_topics: list[str] = []
    observations: list[str] = []
    feedback_count: int = 0
    last_feedback_at: datetime | None = None
    updated_at: datetime | None = None
