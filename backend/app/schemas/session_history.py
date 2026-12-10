"""Phase 13 session-history / comparison schemas.

Every field comes from the student's real persisted documents
(`learning_sessions`, `messages`, `feedback`, `assessment_results`).
Missing evidence is reported as null / empty with an honest label in the
UI — never invented. `recommended_difficulty` is recomputed with the
Phase 12 engine from attempts timestamped up to that session's end
(`difficulty_source` says so); it is null when fewer than 3 such
attempts exist.
"""

from datetime import datetime

from pydantic import BaseModel, Field


class SessionFeedbackEntry(BaseModel):
    feedback_id: str = ""
    category: str = ""
    rating: int = 0
    comment: str = ""
    topic: str = ""
    created_at: datetime | None = None


class SessionFeedbackSummary(BaseModel):
    count: int = 0  # feedback docs linked to this session (user + session_id)
    average_rating: float | None = None
    entries: list[SessionFeedbackEntry] = []


class SessionAssessmentSummary(BaseModel):
    attempts: int = 0  # assessment_results linked to this session
    average_percent: float | None = None  # backend-computed marks (Phase 10)
    correct_attempts: int = 0
    incorrect_attempts: int = 0
    topics: list[str] = []  # topics practised in linked attempts
    difficulties: list[str] = []


class SessionDifficultySummary(BaseModel):
    sufficient_data: bool = False
    recommended_difficulty: str | None = None  # easy|medium|hard, else null
    reason: str = ""
    attempts_reviewed: int = 0
    average_score_percent: float | None = None
    source: str = "recomputed_from_attempts_up_to_session_end"


class SessionDetailResponse(BaseModel):
    user_id: str
    session_id: str = ""
    session_number: int = 0
    started_at: datetime | None = None
    ended_at: datetime | None = None
    last_activity_at: datetime | None = None
    goal_text: str = ""
    summary: str = ""
    topics_covered: list[str] = []  # stored on the session doc (assistant turns)
    message_count: int = 0
    explanation_style: str | None = None  # from preferences_snapshot
    adaptive_guidance: list[str] = []  # frozen in snapshot by Phase 12
    recommended_difficulty: SessionDifficultySummary = Field(default_factory=SessionDifficultySummary)
    feedback: SessionFeedbackSummary = Field(default_factory=SessionFeedbackSummary)
    assessments: SessionAssessmentSummary = Field(default_factory=SessionAssessmentSummary)


class SessionListResponse(BaseModel):
    user_id: str
    count: int = 0
    sessions: list[SessionDetailResponse] = []  # chronological (session_number asc)


class SessionComparisonResponse(BaseModel):
    user_id: str
    first_session_number: int = 1
    second_session_number: int = 5
    available: bool = False  # True only when BOTH sessions exist for this user
    missing_sessions: list[str] = []  # e.g. ["Session 5 was not found for this user."]
    session_a: SessionDetailResponse | None = None
    session_b: SessionDetailResponse | None = None
    changes: list[str] = []  # factual differences from stored fields (no invented improvement claims)
