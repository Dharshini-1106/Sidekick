"""Learning plan generation + storage logic (Phase 8).

Pipeline (same step-by-step shape as the LangGraph nodes):
    profile from MongoDB -> structured prompt -> AI provider -> validate JSON
    -> fix authoritative fields from the profile -> save to learning_plans

Nothing is saved when the profile is missing, the duration is missing,
AI provider is unavailable, or the AI output fails validation.
OpenRouterNotConfigured / OpenRouterRequestError from the AI provider service are
propagated unchanged so the route can map them to 503/502.
"""

import json
import uuid
from datetime import datetime, timezone

from pydantic import ValidationError

from app.schemas.learning_plan import LearningPlanContent

DEADLINE_FOLLOW_UP = (
    "How many weeks do you have to prepare before your placement attempts/interviews? "
    "Enter your preparation duration in weeks and generate again — PrepMate will not guess a deadline."
)


class ProfileNotFound(Exception):
    """Raised when no student profile exists for the user_id."""


class DeadlineMissing(Exception):
    """Raised when no preparation duration was provided anywhere."""


class InvalidPlanOutput(Exception):
    """Raised when AI provider's reply is not valid, complete plan JSON."""


class PlanNotFound(Exception):
    """Raised when the user has no saved learning plan yet."""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _join(values, fallback="none provided") -> str:
    items = [str(v).strip() for v in (values or []) if str(v).strip()]
    return ", ".join(items) if items else fallback


def build_plan_prompt(profile: dict, duration_weeks: int) -> str:
    """Build the AI provider prompt from the student's REAL profile fields only."""
    return (
        "You are PrepMate AI. Create a personalized placement preparation "
        "learning plan as JSON ONLY (no markdown fences, no extra text).\n\n"
        "Student profile (use exactly these facts, do not invent others):\n"
        f"- Name: {profile.get('name', '')}\n"
        f"- Target role: {profile.get('target_role', '')}\n"
        f"- Programming languages known: {_join(profile.get('programming_languages'))}\n"
        f"- Current technical skills: {_join(profile.get('current_skills'))}\n"
        f"- Difficult topics (prioritise these): {_join(profile.get('difficult_topics'))}\n"
        f"- Preparation goals: {_join(profile.get('preparation_goals'))}\n"
        f"- Preferred explanation style: {profile.get('explanation_style', 'simple')}\n"
        f"- Preferred learning method: {profile.get('learning_method', 'examples')}\n"
        f"- Available study time per day: {profile.get('study_time_minutes', 60)} minutes\n"
        f"- Preparation duration: {duration_weeks} weeks\n\n"
        "Return JSON with exactly this shape:\n"
        "{\n"
        '  "title": "short plan title",\n'
        '  "overall_goal": "one-two sentence overall preparation goal",\n'
        '  "phases": [\n'
        "    {\n"
        '      "phase_number": 1,\n'
        '      "name": "phase name",\n'
        '      "weeks": "Week 1-2",\n'
        '      "objective": "what this phase achieves",\n'
        '      "topics": ["topic", "..."],\n'
        '      "daily_tasks": ["small daily task", "..."],\n'
        '      "practice_activities": ["practice activity", "..."],\n'
        '      "milestone": "how success is checked at the end of this phase"\n'
        "    }\n"
        "  ],\n"
        '  "milestones": ["overall milestone", "..."]\n'
        "}\n\n"
        f"Rules: cover exactly {duration_weeks} week(s) across the phases; "
        "daily tasks must fit the available study time per day; match tasks to the "
        "preferred learning method and explanation style; build on current skills "
        "and languages and give extra weight to difficult topics; keep language "
        "simple and beginner-friendly."
    )


def parse_plan_content(raw_text: str) -> LearningPlanContent:
    """Parse + validate AI provider's JSON reply. Raises InvalidPlanOutput on any problem."""
    text = (raw_text or "").strip()
    if text.startswith("```"):
        # Tolerate a markdown fence even though the prompt forbids it.
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:].strip()
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise InvalidPlanOutput("AI provider did not return JSON object")
    try:
        data = json.loads(text[start : end + 1])
        return LearningPlanContent.model_validate(data)
    except (json.JSONDecodeError, ValidationError, TypeError) as exc:
        raise InvalidPlanOutput("AI provider returned invalid plan JSON") from exc


def get_profile_document(profile_collection, user_id: str) -> dict:
    """Return the real profile or raise ProfileNotFound (never invent one)."""
    profile = profile_collection.find_one({"user_id": user_id})
    if profile is None:
        raise ProfileNotFound(user_id)
    return profile


def resolve_duration_weeks(payload_duration: int | None) -> int:
    """Duration must be explicitly provided — it is never guessed."""
    if payload_duration is None:
        raise DeadlineMissing(DEADLINE_FOLLOW_UP)
    return payload_duration


def generate_and_save_plan(profile_collection, plans_collection, ai_service, user_id: str, duration_weeks: int | None) -> dict:
    """Full pipeline: profile -> prompt -> AI provider -> validate -> save new plan doc."""
    profile = get_profile_document(profile_collection, user_id)
    duration = resolve_duration_weeks(duration_weeks)

    raw = ai_service.generate(build_plan_prompt(profile, duration))
    content = parse_plan_content(raw)

    now = _now()
    document = {
        "plan_id": uuid.uuid4().hex,
        "user_id": user_id,
        # Authoritative fields come from the profile, not from the AI text.
        "target_role": profile.get("target_role", ""),
        "daily_study_minutes": int(profile.get("study_time_minutes") or 60),
        "duration_weeks": duration,
        "title": content.title,
        "overall_goal": content.overall_goal,
        "phases": [phase.model_dump() for phase in content.phases],
        "milestones": content.milestones,
        "status": "draft",  # student approves via PUT before it counts as the plan
        "progress_status": "not_started",
        "created_at": now,
        "updated_at": now,
    }
    plans_collection.insert_one(document)
    return document


def get_latest_plan(plans_collection, user_id: str) -> dict | None:
    """Most recently created plan for this user, or None."""
    return plans_collection.find_one({"user_id": user_id}, sort=[("created_at", -1)])


def require_latest_plan(plans_collection, user_id: str) -> dict:
    plan = get_latest_plan(plans_collection, user_id)
    if plan is None:
        raise PlanNotFound(user_id)
    return plan


def apply_plan_updates(plans_collection, user_id: str, changes: dict) -> dict:
    """Apply status/progress changes to the LATEST plan and return it."""
    latest = require_latest_plan(plans_collection, user_id)
    changes = dict(changes)
    changes["updated_at"] = _now()
    plans_collection.update_one(
        {"user_id": user_id, "plan_id": latest["plan_id"]},
        {"$set": changes},
    )
    return require_latest_plan(plans_collection, user_id)
