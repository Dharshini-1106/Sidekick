"""Learning plan schemas (Phase 8).

Two layers:
- LearningPlanContent: the document AI provider must return (validated with
  Pydantic before anything is saved — invalid AI output is rejected).
- API request/response models: what the frontend sends and receives.
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

PlanStatus = Literal["draft", "approved"]
ProgressStatus = Literal["not_started", "in_progress", "completed", "paused"]


class PlanPhase(BaseModel):
    """One phase/week-block inside a plan."""

    phase_number: int = Field(ge=1, le=52)
    name: str = Field(min_length=1, max_length=120)
    weeks: str = Field(min_length=1, max_length=60)  # e.g. "Week 1-2"
    objective: str = Field(min_length=1, max_length=500)
    topics: list[str] = Field(min_length=1, max_length=20)
    daily_tasks: list[str] = Field(min_length=1, max_length=20)
    practice_activities: list[str] = Field(min_length=1, max_length=20)
    milestone: str = Field(min_length=1, max_length=300)


class LearningPlanContent(BaseModel):
    """Structured plan AI provider is asked to return as JSON."""

    title: str = Field(min_length=1, max_length=150)
    overall_goal: str = Field(min_length=1, max_length=500)
    phases: list[PlanPhase] = Field(min_length=1, max_length=52)
    milestones: list[str] = Field(default_factory=list, max_length=30)


class GeneratePlanRequest(BaseModel):
    """POST /api/learning-plan/generate input.

    `duration_weeks` is the preparation timeline the student provides.
    It is never invented: when missing, the API asks a follow-up (400).
    """

    user_id: str = Field(min_length=1, max_length=100)
    duration_weeks: int | None = Field(default=None, ge=1, le=52)

    @field_validator("user_id", mode="before")
    @classmethod
    def _trim_user_id(cls, value):
        return value.strip() if isinstance(value, str) else value


class UpdatePlanRequest(BaseModel):
    """PUT /api/learning-plan/{user_id}: approve, progress, or regenerate."""

    status: PlanStatus | None = None
    progress_status: ProgressStatus | None = None
    # Providing a (different) duration regenerates the plan with the AI provider.
    duration_weeks: int | None = Field(default=None, ge=1, le=52)


class LearningPlanResponse(BaseModel):
    """Saved plan returned to the frontend (never includes Mongo _id)."""

    plan_id: str
    user_id: str
    title: str
    target_role: str
    overall_goal: str
    duration_weeks: int
    daily_study_minutes: int
    phases: list[PlanPhase]
    milestones: list[str] = []
    status: PlanStatus = "draft"
    progress_status: ProgressStatus = "not_started"
    created_at: datetime
    updated_at: datetime
