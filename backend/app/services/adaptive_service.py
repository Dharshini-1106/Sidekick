"""Adaptive learning recommendations (Phase 12) — deterministic, no AI.

Inputs are ONLY the student's real stored documents:
- learning_preferences (Phase 11 confirmed booleans + evidence counts)
- long_term_memory (Phase 11 summary/labels/difficult topics)
- assessment_results (Phase 10 attempts with backend-computed marks)
- feedback (Phase 11 submissions, for per-topic difficulty reports)

Nothing is adapted from a single isolated answer/comment: difficulty
recommendations need >= MIN_ATTEMPTS_FOR_DIFFICULTY scored attempts in the
recent window, topic recommendations need >=2 attempts or >=2 feedback
reports. Every recommendation carries its reason + evidence so the student
can see exactly why it changed. Manual student choices always win —
this service only *recommends*; callers decide.
"""

from collections import Counter
from datetime import datetime, timezone

from app.services.memory_service import load_feedback_documents, preference_labels, topic_difficulty_signal

# --- thresholds (documented in docs/API.md) -----------------------------------
RECENT_ATTEMPTS_LIMIT = 20   # attempts loaded for analysis
DIFFICULTY_WINDOW = 10       # most recent attempts used for difficulty
MIN_ATTEMPTS_FOR_DIFFICULTY = 3
LOW_AVG_PERCENT = 50         # below -> easier + revision
HIGH_AVG_PERCENT = 80        # at/above (with enough attempts) -> step up
TREND_DELTA_PERCENT = 10     # half-vs-half difference for improving/declining

LEVEL_ORDER = ["easy", "medium", "hard"]
_PRIORITY_RANK = {"high": 0, "medium": 1, "low": 2}

TEACHING_GUIDANCE = {
    "prefers_simple_explanations": "Use simple explanations in short sentences.",
    "prefers_step_by_step": "Teach step-by-step: one small step at a time, checking understanding.",
    "needs_more_practical_examples": "Include practical, real-life examples.",
    "prefers_shorter_explanations": "Keep explanations short and focused; expand only when asked.",
    "wants_more_practice": "Offer extra practice questions after teaching.",
}


def _timestamp(document: dict) -> datetime:
    value = document.get("evaluated_at") or document.get("created_at")
    return value if isinstance(value, datetime) else datetime.min.replace(tzinfo=timezone.utc)


def score_percent(document: dict) -> float | None:
    """Attempt score % from backend-computed marks (None when unscorable)."""
    max_marks = float(document.get("max_marks") or 0)
    if max_marks <= 0:
        return None
    return round(float(document.get("marks_awarded") or 0) / max_marks * 100, 2)


def load_recent_assessments(assessments_collection, user_id: str, limit: int = RECENT_ATTEMPTS_LIMIT) -> list[dict]:
    """Recent attempts for this user only, newest first (any order is fine —
    compute_recommendations re-sorts chronologically)."""
    cursor = assessments_collection.find({"user_id": user_id})
    cursor = cursor.sort("evaluated_at", -1).limit(limit)
    return list(cursor)


# --------------------------------------------------------------------- helpers

def _percent_text(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.0f}%"


def _mode_level(difficulties: list[str]) -> str:
    counts = Counter(d for d in difficulties if d in LEVEL_ORDER)
    if not counts:
        return "medium"
    # Most frequent level wins; ties break medium > easy > hard (documented).
    return max(counts, key=lambda level: (counts[level], LEVEL_ORDER.index(level) == 1, -LEVEL_ORDER.index(level)))


def _step_up(level: str) -> str:
    index = LEVEL_ORDER.index(level) if level in LEVEL_ORDER else 1
    return LEVEL_ORDER[min(index + 1, len(LEVEL_ORDER) - 1)]


def _trend(window: list[dict]) -> str:
    if len(window) < 4:
        return "steady"
    scores = [score_percent(doc) for doc in window]
    scores = [s for s in scores if s is not None]
    if len(scores) < 4:
        return "steady"
    half = len(scores) // 2
    first_avg = sum(scores[:half]) / half
    second_avg = sum(scores[half:]) / (len(scores) - half)
    if second_avg - first_avg >= TREND_DELTA_PERCENT:
        return "improving"
    if first_avg - second_avg >= TREND_DELTA_PERCENT:
        return "declining"
    return "steady"


def _level_counts(window: list[dict]) -> dict[str, int]:
    counts = Counter(doc.get("difficulty", "") for doc in window)
    return {level: counts.get(level, 0) for level in LEVEL_ORDER if counts.get(level)}


def _confirmed_flags(preferences_doc: dict | None, memory_doc: dict | None) -> dict[str, bool]:
    flags: dict[str, bool] = {}
    if preferences_doc:
        for field in TEACHING_GUIDANCE:
            flags[field] = bool(preferences_doc.get(field))
    if memory_doc and isinstance(memory_doc.get("preferences"), dict):
        for field in TEACHING_GUIDANCE:
            flags.setdefault(field, bool(memory_doc["preferences"].get(field)))
    return flags


def _teaching_recommendations(flags: dict[str, bool], preferences_doc: dict | None) -> list[str]:
    lines = [text for field, text in TEACHING_GUIDANCE.items() if flags.get(field)]
    observations = (preferences_doc or {}).get("practice_difficulty_observations") or {}
    if observations.get("too_hard", 0) >= 2:
        lines.append("Start practice sets at Easy difficulty and build up gradually.")
    if observations.get("too_easy", 0) >= 2:
        lines.append("Include some harder questions to avoid boredom — but only step up when scores stay high.")
    return lines


# ------------------------------------------------------------------ main rules

def compute_recommendations(
    preferences_doc: dict | None,
    memory_doc: dict | None,
    assessments: list[dict],
    feedback_documents: list[dict] | None = None,
) -> dict:
    """Pure computation over already-loaded documents (no DB access)."""
    feedback_documents = feedback_documents or []
    scored = [doc for doc in assessments if score_percent(doc) is not None]
    scored.sort(key=_timestamp)
    window = scored[-DIFFICULTY_WINDOW:]

    # --- difficulty recommendation -------------------------------------------
    attempts_reviewed = len(window)
    level_attempts = _level_counts(window)
    average = (sum(score_percent(doc) for doc in window) / attempts_reviewed) if attempts_reviewed else None
    trend = _trend(window) if attempts_reviewed >= MIN_ATTEMPTS_FOR_DIFFICULTY else "insufficient"

    if attempts_reviewed < MIN_ATTEMPTS_FOR_DIFFICULTY:
        sufficient = False
        recommended = None
        reason = (
            f"Only {attempts_reviewed} scored practice attempt(s) so far — PrepMate needs at least "
            f"{MIN_ATTEMPTS_FOR_DIFFICULTY} before recommending a difficulty. Choose a difficulty "
            "manually, or continue at Medium until you have attempted a few questions."
        )
    else:
        sufficient = True
        base_level = _mode_level([doc.get("difficulty", "") for doc in window])
        if average < LOW_AVG_PERCENT:
            recommended = "easy"
        elif average >= HIGH_AVG_PERCENT:
            recommended = _step_up(base_level)
        else:
            recommended = base_level
        if recommended == "easy" and average < LOW_AVG_PERCENT:
            reason = (
                f"Recent average is {_percent_text(average)} across the last {attempts_reviewed} attempts — "
                "Easy questions plus revising the basics will rebuild confidence before moving up."
            )
        elif average >= HIGH_AVG_PERCENT and recommended != base_level:
            reason = (
                f"Recent average is {_percent_text(average)} across the last {attempts_reviewed} attempts, "
                f"mostly at {base_level} level — consistently strong, so PrepMate recommends {recommended}."
            )
        elif average >= HIGH_AVG_PERCENT:
            reason = (
                f"Recent average is {_percent_text(average)} across the last {attempts_reviewed} attempts "
                "at Hard level — already the highest level, keep practising Hard questions."
            )
        else:
            reason = (
                f"Recent average is {_percent_text(average)} across the last {attempts_reviewed} attempts — "
                f"performance is best matched to {recommended}, so PrepMate keeps that level for now."
            )
        if trend == "improving":
            reason += " Scores are trending up."
        elif trend == "declining":
            reason += " Scores are trending down, so do not push to harder questions yet."

    # --- teaching guidance + confirmed preferences ----------------------------
    flags = _confirmed_flags(preferences_doc, memory_doc)
    confirmed = preference_labels(preferences_doc)
    if not confirmed and memory_doc and memory_doc.get("confirmed_preferences"):
        confirmed = list(memory_doc["confirmed_preferences"])
    teaching = _teaching_recommendations(flags, preferences_doc)

    # --- per-topic evidence ----------------------------------------------------
    topic_attempts: dict[str, list[dict]] = {}
    topic_display: dict[str, str] = {}
    for doc in scored:
        topic = (doc.get("topic") or "").strip()
        if not topic:
            continue
        key = topic.lower()
        topic_display.setdefault(key, topic)
        topic_attempts.setdefault(key, []).append(doc)

    feedback_counts: dict[str, int] = {}
    for doc in feedback_documents:
        if topic_difficulty_signal(doc):
            topic = (doc.get("topic") or "").strip()
            key = topic.lower()
            topic_display.setdefault(key, topic)
            feedback_counts[key] = feedback_counts.get(key, 0) + 1

    recommendations: list[dict] = []
    handled: set[str] = set()
    for key, docs in topic_attempts.items():
        if len(docs) < 2:
            continue
        handled.add(key)
        topic = topic_display[key]
        percents = [score_percent(doc) for doc in docs]
        avg = sum(percents) / len(percents)
        incorrect = sum(1 for doc in docs if not doc.get("is_correct"))
        reports = feedback_counts.get(key, 0)
        source = "assessments+feedback" if reports else "assessments"
        evidence = {
            "attempts": len(docs),
            "average_percent": round(avg, 1),
            "incorrect_attempts": incorrect,
            "feedback_reports": reports,
            "source": source,
        }
        extra = f" Also reported as difficult in {reports} feedback entries." if reports else ""
        if avg < LOW_AVG_PERCENT:
            priority = "high" if len(docs) >= 3 else "medium"
            action = f"Revise {topic} basics first, then practise easy {topic} questions."
            reason_text = f"Repeated low scores: average {_percent_text(avg)} over {len(docs)} attempts.{extra}"
        elif avg >= HIGH_AVG_PERCENT and len(docs) >= 3:
            priority = "low"
            action = f"Continue practising {topic} — recent performance is strong."
            reason_text = f"Average {_percent_text(avg)} over {len(docs)} attempts.{extra}"
        elif avg < 70:
            priority = "medium"
            action = f"Practise more {topic} questions at the recommended difficulty."
            reason_text = f"Average {_percent_text(avg)} over {len(docs)} attempts needs consolidation.{extra}"
        else:
            continue  # 70-79% or too little data: performing fine, no recommendation
        recommendations.append({
            "topic": topic, "action": action, "reason": reason_text,
            "priority": priority, "evidence": evidence,
        })

    for key, reports in feedback_counts.items():
        if key in handled or reports < 2:
            continue
        topic = topic_display[key]
        recommendations.append({
            "topic": topic,
            "action": f"Revisit {topic} with worked examples before more practice.",
            "reason": f"You reported {topic} as difficult in {reports} feedback entries.",
            "priority": "medium",
            "evidence": {
                "attempts": 0, "average_percent": None, "incorrect_attempts": 0,
                "feedback_reports": reports, "source": "feedback",
            },
        })

    recommendations.sort(
        key=lambda r: (
            _PRIORITY_RANK.get(r["priority"], 9),
            -(r["evidence"]["attempts"] + r["evidence"]["feedback_reports"]),
            r["topic"].lower(),
        )
    )
    weak_topics = [r["topic"] for r in recommendations if r["priority"] in ("high", "medium")]

    return {
        "sufficient_data": sufficient,
        "recommended_difficulty": recommended,
        "difficulty_reason": reason,
        "attempts_reviewed": attempts_reviewed,
        "average_score_percent": round(average, 1) if average is not None else None,
        "score_trend": trend,
        "level_attempts": level_attempts,
        "confirmed_preferences": confirmed,
        "teaching_recommendations": teaching,
        "weak_topics": weak_topics,
        "topic_recommendations": recommendations,
        "feedback_count": len(feedback_documents),
    }


def build_recommendations_for_user(
    preferences_collection, memory_collection, assessments_collection, feedback_collection, user_id: str
) -> dict:
    """Load the student's real documents and compute recommendations."""
    # NOTE: `is not None`, never truthiness — PyMongo Collection objects
    # raise NotImplementedError on bool() (live-Atlas check caught this).
    preferences_doc = preferences_collection.find_one({"user_id": user_id}) if preferences_collection is not None else None
    memory_doc = memory_collection.find_one({"user_id": user_id}) if memory_collection is not None else None
    assessments = load_recent_assessments(assessments_collection, user_id) if assessments_collection is not None else []
    feedback_documents = load_feedback_documents(feedback_collection, user_id) if feedback_collection is not None else []
    result = compute_recommendations(preferences_doc, memory_doc, assessments, feedback_documents)
    return {"user_id": user_id, **result}


def build_assistant_context(recommendations: dict | None) -> str:
    """Format recommendations as a prompt block ("" when nothing to adapt)."""
    if not recommendations:
        return ""
    lines: list[str] = []
    for line in recommendations.get("teaching_recommendations") or []:
        lines.append(f"- {line}")
    recommended = recommendations.get("recommended_difficulty")
    if recommended:
        lines.append(
            f"- Recommended practice difficulty: {recommended.capitalize()} — "
            f"{recommendations.get('difficulty_reason', '')}"
        )
    for rec in (recommendations.get("topic_recommendations") or [])[:3]:
        if rec.get("priority") not in ("high", "medium"):
            continue
        evidence = rec.get("evidence") or {}
        if evidence.get("average_percent") is not None:
            evidence_text = (
                f"{evidence.get('attempts', 0)} attempts, average {evidence['average_percent']:.0f}%"
            )
        else:
            evidence_text = f"reported difficult in {evidence.get('feedback_reports', 0)} feedback entries"
        lines.append(
            f"- Needs attention ({rec['priority']} priority): {rec['topic']} — {rec['action']} "
            f"Evidence: {evidence_text}."
        )
    if not lines:
        return ""
    body = "\n".join(lines)
    return (
        "Adaptive guidance (computed from this student's real saved feedback and "
        f"practice attempts — apply it in your answer):\n{body}\n\n"
    )
