"""Adaptive recommendation schemas (Phase 12).

Every field is derived on the backend from the student's real stored
preferences, feedback and assessment_results — never invented. When data
is insufficient, `sufficient_data` is False and `recommended_difficulty`
is null; the frontend must say so honestly instead of showing a guess.
Student manual choices always override these recommendations.
"""

from pydantic import BaseModel, Field


class TopicRecommendationEvidence(BaseModel):
    attempts: int = 0
    average_percent: float | None = None
    incorrect_attempts: int = 0
    feedback_reports: int = 0
    source: str = ""  # "assessments" | "feedback" | "assessments+feedback"


class TopicRecommendation(BaseModel):
    topic: str
    action: str
    reason: str
    priority: str  # "high" | "medium" | "low"
    evidence: TopicRecommendationEvidence


class AdaptiveRecommendationsResponse(BaseModel):
    user_id: str
    sufficient_data: bool = False
    recommended_difficulty: str | None = None  # "easy"|"medium"|"hard"
    difficulty_reason: str = ""
    attempts_reviewed: int = 0
    average_score_percent: float | None = None
    score_trend: str = "insufficient"  # insufficient|improving|declining|steady
    level_attempts: dict[str, int] = Field(default_factory=dict)
    confirmed_preferences: list[str] = []
    teaching_recommendations: list[str] = []
    weak_topics: list[str] = []
    topic_recommendations: list[TopicRecommendation] = []
    feedback_count: int = 0
