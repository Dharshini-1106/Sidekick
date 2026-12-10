"""Student profile request/response schemas (Phase 5).

Pydantic validates every incoming field before it can reach MongoDB:
strings are trimmed, lists are cleaned, numbers must be in sensible
ranges, and choice fields only accept the values the frontend offers.
Invalid input automatically becomes HTTP 422 from FastAPI.
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

ExplanationStyle = Literal["simple", "detailed", "step-by-step"]
LearningMethod = Literal["examples", "coding", "theory"]


def _clean_str_list(value: list[str]) -> list[str]:
    """Trim each item, drop blanks, remove duplicates (keep order)."""
    seen: set[str] = set()
    cleaned: list[str] = []
    for item in value or []:
        text = str(item).strip()
        if text and text.lower() not in seen:
            seen.add(text.lower())
            cleaned.append(text)
    return cleaned


class StudentProfileCreate(BaseModel):
    """Data sent by the onboarding form to POST /api/profile."""

    # Development user id (no login/auth in this phase). Optional:
    # when omitted the backend generates one. The React demo uses
    # "dev-user-001" so the same demo student can be edited later.
    user_id: str | None = Field(default=None, max_length=100)

    # Basic education details
    name: str = Field(min_length=1, max_length=100)
    college_name: str = Field(default="", max_length=150)
    degree_and_department: str = Field(default="", max_length=150)
    current_semester: int | None = Field(default=None, ge=1, le=12)
    expected_graduation_year: int | None = Field(default=None, ge=2024, le=2035)
    cgpa: float | None = Field(default=None, ge=0, le=10)

    # Placement preparation details
    target_role: str = Field(min_length=1, max_length=100)
    programming_languages: list[str] = Field(default_factory=list, max_length=20)
    current_skills: list[str] = Field(default_factory=list, max_length=30)
    difficult_topics: list[str] = Field(default_factory=list, max_length=30)
    preparation_goals: list[str] = Field(default_factory=list, max_length=30)

    # Learning preferences
    explanation_style: ExplanationStyle = "simple"
    learning_method: LearningMethod = "examples"
    study_time_minutes: int = Field(default=60, ge=5, le=600)

    @field_validator("user_id", "name", "college_name", "degree_and_department", "target_role", mode="before")
    @classmethod
    def _trim_strings(cls, value):
        return value.strip() if isinstance(value, str) else value

    @field_validator("programming_languages", "current_skills", "difficult_topics", "preparation_goals", mode="before")
    @classmethod
    def _clean_lists(cls, value):
        return _clean_str_list(value if isinstance(value, list) else [])


class StudentProfileUpdate(BaseModel):
    """Data for PUT /api/profile/{user_id}. All fields optional (partial update)."""

    name: str | None = Field(default=None, min_length=1, max_length=100)
    college_name: str | None = Field(default=None, max_length=150)
    degree_and_department: str | None = Field(default=None, max_length=150)
    current_semester: int | None = Field(default=None, ge=1, le=12)
    expected_graduation_year: int | None = Field(default=None, ge=2024, le=2035)
    cgpa: float | None = Field(default=None, ge=0, le=10)
    target_role: str | None = Field(default=None, min_length=1, max_length=100)
    programming_languages: list[str] | None = Field(default=None, max_length=20)
    current_skills: list[str] | None = Field(default=None, max_length=30)
    difficult_topics: list[str] | None = Field(default=None, max_length=30)
    preparation_goals: list[str] | None = Field(default=None, max_length=30)
    explanation_style: ExplanationStyle | None = None
    learning_method: LearningMethod | None = None
    study_time_minutes: int | None = Field(default=None, ge=5, le=600)

    @field_validator("name", "college_name", "degree_and_department", "target_role", mode="before")
    @classmethod
    def _trim_strings(cls, value):
        return value.strip() if isinstance(value, str) else value

    @field_validator("programming_languages", "current_skills", "difficult_topics", "preparation_goals", mode="before")
    @classmethod
    def _clean_lists(cls, value):
        if value is None:
            return None
        return _clean_str_list(value if isinstance(value, list) else [])


class StudentProfileResponse(BaseModel):
    """Profile JSON returned to the frontend (never includes Mongo _id)."""

    user_id: str
    name: str
    college_name: str = ""
    degree_and_department: str = ""
    current_semester: int | None = None
    expected_graduation_year: int | None = None
    cgpa: float | None = None
    target_role: str
    programming_languages: list[str] = []
    current_skills: list[str] = []
    difficult_topics: list[str] = []
    preparation_goals: list[str] = []
    explanation_style: ExplanationStyle = "simple"
    learning_method: LearningMethod = "examples"
    study_time_minutes: int = 60
    created_at: datetime
    updated_at: datetime
