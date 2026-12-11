"""Practice request/response schemas (Phase 10).

Two families live here:
- API schemas (what the frontend sends/receives). Student-facing question
  objects deliberately have NO correct_answer/explanation fields — answers
  are only revealed after submission.
- Internal AI provider payload schemas (validated with Pydantic before anything
  is saved). Marks are always computed on the backend from these values,
  never trusted from AI text alone beyond the validated fields.
"""

from typing import Literal

from pydantic import BaseModel, Field, field_validator

Difficulty = Literal["easy", "medium", "hard"]
# Phase 12: students may also ask PrepMate to pick adaptively from their
# real attempt history; manual levels always override the recommendation.
RequestDifficulty = Literal["easy", "medium", "hard", "adaptive"]
QuestionType = Literal["mcq", "short_answer"]

MAX_QUESTIONS_PER_SET = 5


def _trim(value):
    """Trim strings; blank becomes None so min_length validation rejects it."""
    if isinstance(value, str):
        trimmed = value.strip()
        return trimmed or None if trimmed == "" else trimmed
    return value


# --------------------------------------------------------------------- requests

class GeneratePracticeRequest(BaseModel):
    """Input for POST /api/practice/generate."""

    user_id: str = Field(min_length=1, max_length=100)
    # Optional: link generated questions (and their future assessments) to
    # one of the student's real sessions. Null/blank = unlinked (previous
    # behaviour); never inferred or fabricated.
    session_id: str | None = Field(default=None, max_length=100)
    topic: str = Field(min_length=1, max_length=100)
    difficulty: RequestDifficulty = "medium"
    question_type: QuestionType = "mcq"
    count: int = Field(default=3, ge=1, le=MAX_QUESTIONS_PER_SET)

    @field_validator("user_id", "topic", "session_id", mode="before")
    @classmethod
    def _trim_request(cls, value):
        return _trim(value)


class SubmitPracticeAnswerRequest(BaseModel):
    """Input for POST /api/practice/submit.

    For MCQs `answer` is the exact text of the selected option; for
    short-answer questions it is the student's typed answer.
    """

    user_id: str = Field(min_length=1, max_length=100)
    question_id: str = Field(min_length=1, max_length=100)
    answer: str = Field(min_length=1, max_length=2000)

    @field_validator("user_id", "question_id", "answer", mode="before")
    @classmethod
    def _trim_submission(cls, value):
        return _trim(value)


# --------------------------------------------------------------------- responses

class StudentQuestion(BaseModel):
    """One question as the student is allowed to see it (before submitting)."""

    question_id: str
    topic: str
    difficulty: str
    question_type: str
    question: str
    options: list[str] = []  # MCQ only; empty for short-answer
    marks: float


class GeneratePracticeResponse(BaseModel):
    user_id: str
    topic: str
    difficulty: str  # resolved level actually used for generation
    question_type: str
    questions: list[StudentQuestion]
    # Phase 12 transparency: how the difficulty was chosen and why.
    difficulty_selection: str = "manual"  # "manual" | "adaptive"
    difficulty_reason: str = ""


class PracticeEvaluationResponse(BaseModel):
    """Result of one submission — answers/explanations revealed only now."""

    user_id: str
    question_id: str
    topic: str
    difficulty: str
    question_type: str
    submitted_answer: str
    is_correct: bool
    marks_awarded: float
    max_marks: float
    feedback: str
    correct_answer: str
    explanation: str
    key_concepts_covered: list[str] = []
    missing_points: list[str] = []


class PracticeHistoryItem(BaseModel):
    question_id: str
    topic: str
    difficulty: str
    question_type: str
    submitted_answer: str
    is_correct: bool
    marks_awarded: float
    max_marks: float
    feedback: str


class PracticeHistoryResponse(BaseModel):
    user_id: str
    total_attempts: int
    results: list[PracticeHistoryItem]


# ------------------------------------------------- internal AI provider payloads

class GeneratedQuestion(BaseModel):
    """One question inside AI provider's JSON reply (backend-only fields included)."""

    question: str = Field(min_length=1, max_length=2000)
    options: list[str] = Field(default_factory=list, max_length=4)
    correct_answer: str = Field(min_length=1, max_length=2000)
    explanation: str = Field(min_length=1, max_length=2000)
    marks: float = Field(ge=1, le=20)


class GeneratedQuestionsPayload(BaseModel):
    questions: list[GeneratedQuestion] = Field(min_length=1, max_length=MAX_QUESTIONS_PER_SET)


class ShortAnswerEvaluation(BaseModel):
    """AI provider's structured judgement of a short answer (marks computed later)."""

    is_correct: bool
    score_percent: int = Field(ge=0, le=100)
    feedback: str = Field(min_length=1, max_length=2000)
    key_concepts_covered: list[str] = Field(default_factory=list, max_length=10)
    missing_points: list[str] = Field(default_factory=list, max_length=10)
