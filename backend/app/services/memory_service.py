"""Feedback storage + deterministic preference/memory derivation (Phase 11).

Flow (no AI involved — every step is explainable):
    feedback_raw -> signals (keyword rules + structured fields)
    signals      -> preference fields (confirmed only when support >= 2
                    and support > oppose; one ambiguous comment or one low
                    rating can never confirm a preference)
    preferences  -> long_term_memory summary/observations (template text
                    built from the same counts)

Storage: `feedback` keeps every submission; `learning_preferences` and
`long_term_memory` hold ONE document per user (unique user_id index),
upserted in place on every recompute — refresh/submit never create
duplicate summaries. Recomputation replays the user's real feedback
documents (newest 500), so contradictory later feedback legitimately
flips a previously confirmed preference. Full conversation history is
never copied into memory; only feedback-derived facts are stored.
"""

import uuid
from datetime import datetime, timezone

# A preference is confirmed only with at least this many supporting signals.
CONFIRM_THRESHOLD = 2
# Recomputation replays at most this many of the user's newest feedback docs.
RECOMPUTE_LIMIT = 500
EVIDENCE_IDS_KEPT = 5

# --- keyword signals (matched against the lowercased comment) ----------------
SIMPLE_KEYWORDS = ("simple", "simply", "simpler", "simplify", "too complicated", "too complex", "easy words", "plain english")
DETAILED_KEYWORDS = ("detailed", "in detail", "in depth", "more detail", "too short", "explain more")
SHORTER_KEYWORDS = ("shorter", "too long", "too lengthy", "brief", "concise", "short explanation")
STEP_KEYWORDS = ("step by step", "step-by-step", "one step at a time", "slowly, step")
STEP_OPPOSE_KEYWORDS = ("no steps", "skip the steps", "just give me the answer", "direct answer")
EXAMPLES_KEYWORDS = ("more examples", "more practical", "practical example", "real-life", "real life", "example-led", "examples help", "with examples")
EXAMPLES_OPPOSE_KEYWORDS = ("no examples", "fewer examples", "skip examples", "theory only")
PRACTICE_KEYWORDS = ("more practice", "more questions", "practice more", "more problems")
PRACTICE_OPPOSE_KEYWORDS = ("less practice", "fewer questions", "too much practice")
DIFFICULT_TOPIC_KEYWORDS = ("difficult", "hard to understand", "confusing", "not clear", "i struggle", "struggling", "hard to follow")

PREFERENCE_LABELS = {
    "prefers_simple_explanations": "Prefers simple explanations",
    "prefers_shorter_explanations": "Prefers shorter explanations",
    "prefers_step_by_step": "Prefers step-by-step teaching",
    "needs_more_practical_examples": "Needs more practical examples",
    "wants_more_practice": "Wants more practice questions",
}

# dimension -> (preference field, support keywords, oppose keywords or ())
DIMENSIONS = {
    "simple": ("prefers_simple_explanations", SIMPLE_KEYWORDS, DETAILED_KEYWORDS),
    "shorter": ("prefers_shorter_explanations", SHORTER_KEYWORDS, DETAILED_KEYWORDS),
    "step_by_step": ("prefers_step_by_step", STEP_KEYWORDS, STEP_OPPOSE_KEYWORDS),
    "examples": ("needs_more_practical_examples", EXAMPLES_KEYWORDS, EXAMPLES_OPPOSE_KEYWORDS),
    "more_practice": ("wants_more_practice", PRACTICE_KEYWORDS, PRACTICE_OPPOSE_KEYWORDS),
}


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _contains(comment_lower: str, keywords) -> bool:
    return any(keyword in comment_lower for keyword in keywords)


def _plural(n: int) -> str:
    return "entry" if n == 1 else "entries"


# ------------------------------------------------------------------- feedback

def save_feedback(feedback_collection, payload: dict) -> dict:
    """Persist one submitted feedback document (with a public feedback_id)."""
    comment = (payload.get("comment") or "").strip()
    document = {
        "user_id": payload["user_id"],
        "feedback_id": uuid.uuid4().hex,
        "session_id": payload.get("session_id") or None,
        "category": payload["category"],
        "rating": int(payload["rating"]),
        "comment": comment,
        # Transparent derived flag (planned schema field): did the comment
        # itself ask for simpler explanation?
        "likes_simple_examples": _contains(comment.lower(), SIMPLE_KEYWORDS),
        "topic": (payload.get("topic") or "").strip(),
        "difficulty_note": payload.get("difficulty_note"),
        "wants_more_practice": payload.get("wants_more_practice"),
        "created_at": now_utc(),
    }
    feedback_collection.insert_one(document)
    return document


def list_feedback(feedback_collection, user_id: str, limit: int = 20) -> list[dict]:
    """Recent feedback for this user only, newest first."""
    cursor = feedback_collection.find({"user_id": user_id})
    cursor = cursor.sort("created_at", -1).limit(limit)
    return list(cursor)


def _load_all_feedback(feedback_collection, user_id: str) -> list[dict]:
    """Newest RECOMPUTE_LIMIT feedback docs, oldest-first for replay."""
    cursor = feedback_collection.find({"user_id": user_id})
    cursor = cursor.sort("created_at", -1).limit(RECOMPUTE_LIMIT)
    return list(reversed(list(cursor)))


# ------------------------------------------------------- preference extraction

def _topic_difficulty_signal(document: dict) -> bool:
    """True when this feedback reports its topic as difficult."""
    if not (document.get("topic") or "").strip():
        return False
    rating = document.get("rating") or 0
    comment = (document.get("comment") or "").lower()
    return rating <= 2 or _contains(comment, DIFFICULT_TOPIC_KEYWORDS)


# Public wrappers for other services (Phase 12 adaptive recommendations
# reuse the exact same replay/signal rules — single source of truth).
def topic_difficulty_signal(document: dict) -> bool:
    return _topic_difficulty_signal(document)


def load_feedback_documents(feedback_collection, user_id: str) -> list[dict]:
    """Newest RECOMPUTE_LIMIT feedback docs, oldest-first (for replay)."""
    return _load_all_feedback(feedback_collection, user_id)


def compute_preferences(feedback_documents: list[dict]) -> dict:
    """Pure, deterministic preference computation over feedback documents.

    A preference field is True only when it has >= CONFIRM_THRESHOLD
    supporting signals AND more support than opposition. Evidence (counts
    and recent feedback_ids) is preserved per dimension.
    """
    support = {dim: 0 for dim in DIMENSIONS}
    oppose = {dim: 0 for dim in DIMENSIONS}
    evidence_ids = {dim: [] for dim in DIMENSIONS}
    topic_counts: dict[str, int] = {}
    topic_display: dict[str, str] = {}
    difficulty_observations = {"too_easy": 0, "just_right": 0, "too_hard": 0}

    for document in feedback_documents:
        comment = (document.get("comment") or "").lower()
        for dimension, (_field, support_kw, oppose_kw) in DIMENSIONS.items():
            matched = _contains(comment, support_kw)
            if dimension == "more_practice" and document.get("wants_more_practice") is True:
                matched = True
            if matched:
                support[dimension] += 1
                evidence_ids[dimension].append(document.get("feedback_id", ""))
            if _contains(comment, oppose_kw):
                oppose[dimension] += 1
        if _topic_difficulty_signal(document):
            topic = (document.get("topic") or "").strip()
            key = topic.lower()
            topic_counts[key] = topic_counts.get(key, 0) + 1
            topic_display.setdefault(key, topic)
        note = document.get("difficulty_note")
        if note in difficulty_observations:
            difficulty_observations[note] += 1

    preferences: dict = {}
    evidence: dict = {}
    for dimension, (field, _s, _o) in DIMENSIONS.items():
        preferences[field] = support[dimension] >= CONFIRM_THRESHOLD and support[dimension] > oppose[dimension]
        evidence[dimension] = {
            "support": support[dimension],
            "oppose": oppose[dimension],
            "feedback_ids": [fid for fid in evidence_ids[dimension] if fid][-EVIDENCE_IDS_KEPT:],
        }

    difficult_topics = [
        topic_display[key]
        for key, count in sorted(topic_counts.items(), key=lambda kv: (-kv[1], kv[0]))
        if count >= CONFIRM_THRESHOLD
    ]
    preferences["difficult_topics_from_feedback"] = difficult_topics[:10]
    preferences["evidence"] = evidence
    preferences["practice_difficulty_observations"] = difficulty_observations
    preferences["feedback_count"] = len(feedback_documents)
    return preferences


def preference_labels(preferences: dict | None) -> list[str]:
    """Human-readable labels for confirmed preferences only."""
    if not preferences:
        return []
    return [label for field, label in PREFERENCE_LABELS.items() if preferences.get(field)]


# ---------------------------------------------------------------------- memory

def _observations(preferences: dict) -> list[str]:
    """Factual observation sentences with counts (never invented)."""
    evidence = preferences.get("evidence") or {}
    templates = {
        "simple": "Mentioned wanting simpler explanations in {n} feedback {word}.",
        "shorter": "Mentioned wanting shorter explanations in {n} feedback {word}.",
        "step_by_step": "Mentioned wanting step-by-step teaching in {n} feedback {word}.",
        "examples": "Mentioned wanting more practical examples in {n} feedback {word}.",
        "more_practice": "Asked for more practice questions in {n} feedback {word}.",
    }
    observations = []
    for dimension, template in templates.items():
        n = (evidence.get(dimension) or {}).get("support", 0)
        if n > 0:
            observations.append(template.format(n=n, word=_plural(n)))
    detailed_n = (evidence.get("simple") or {}).get("oppose", 0)
    if detailed_n > 0:
        observations.append(f"Mentioned wanting more detailed explanations in {detailed_n} feedback {_plural(detailed_n)}.")
    return observations


def build_memory_fields(user_id: str, preferences: dict, feedback_documents: list[dict]) -> dict:
    """Build the long_term_memory fields from computed preferences."""
    labels = preference_labels(preferences)
    difficult = list(preferences.get("difficult_topics_from_feedback") or [])
    observations = _observations(preferences)
    count = len(feedback_documents)

    parts: list[str] = []
    if count:
        parts.append(
            f"Based on {count} feedback {_plural(count)} from this student"
            + (f", they prefer: {', '.join(labels)}." if labels else ". No teaching preference is confirmed yet.")
        )
    else:
        parts.append("No feedback has been submitted yet.")
    if difficult:
        parts.append(f"Topics repeatedly reported as difficult: {', '.join(difficult)}.")
    obs = preferences.get("practice_difficulty_observations") or {}
    bits = [f"{label} ×{obs[label]}" for label in ("too_hard", "too_easy", "just_right") if obs.get(label)]
    if bits:
        parts.append(f"Practice difficulty feedback: {', '.join(bits)}.")

    last_at = feedback_documents[-1].get("created_at") if feedback_documents else None
    return {
        "user_id": user_id,
        "summary": " ".join(parts),
        "confirmed_preferences": labels,
        "difficult_topics": difficult,
        # Alias kept for the planned schema; strengths/completed-topics are
        # NOT populated in Phase 11 (they need assessment evidence, Phase 12+).
        "weak_areas": list(difficult),
        "preferences": {field: bool(preferences.get(field)) for field in PREFERENCE_LABELS},
        "observations": observations,
        "feedback_count": count,
        "last_feedback_at": last_at,
    }


def _upsert(collection, user_id: str, fields: dict) -> dict:
    """Update the user's single document in place, or create it once."""
    now = now_utc()
    existing = collection.find_one({"user_id": user_id})
    if existing is None:
        document = {"user_id": user_id, **fields, "created_at": now, "updated_at": now}
        collection.insert_one(document)
        return document
    updates = {**fields, "updated_at": now}
    collection.update_one({"user_id": user_id}, {"$set": updates})
    return {**existing, **updates}


def refresh_memory(feedback_collection, preferences_collection, memory_collection, user_id: str) -> dict:
    """Recompute preferences + memory from ALL stored feedback; upsert both.

    Returns the long_term_memory document. Safe to call repeatedly: the
    unique user_id indexes guarantee one preferences + one memory doc.
    """
    documents = _load_all_feedback(feedback_collection, user_id)
    preferences = compute_preferences(documents)
    _upsert(preferences_collection, user_id, preferences)
    fields = build_memory_fields(user_id, preferences, documents)
    return _upsert(memory_collection, user_id, fields)


def get_memory(memory_collection, user_id: str) -> dict | None:
    return memory_collection.find_one({"user_id": user_id})
