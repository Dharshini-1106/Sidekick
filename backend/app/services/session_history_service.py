"""Session history + Session 1 vs Session 5 comparison (Phase 13).

Read-only assembly over EXISTING collections — no new collection, no new
documents, no AI provider:

- `learning_sessions`  session identity/order, topics_covered, and the
  `preferences_snapshot` frozen by Phases 9/12 (explanation_style +
  adaptive_guidance actually used that session).
- `messages`           message count for the session (user + session_id).
- `feedback`           entries linked by (user_id, session_id); count 0
  and no entries when none were submitted during that session.
- `assessment_results` attempts linked by session_id for the per-session
  performance summary (backend-computed marks from Phase 10).

Recommended difficulty per session is NOT stored (Phase 12 snapshots
freeze teaching-guidance lines only), so it is recomputed with the exact
Phase 12 engine (`compute_recommendations`) over the student's real
attempts timestamped up to that session's last activity — the same
cumulative-evidence rule the assistant used at the time. Fewer than 3
such attempts -> insufficient/null, honestly. Sessions and every linked
query are strictly scoped by user_id; nothing is borrowed across users
and no session/feedback/attempt is ever invented.
"""

from datetime import datetime, timezone

from app.services.adaptive_service import compute_recommendations, score_percent

# Historical reconstruction loads at most this many of the newest attempts.
ALL_ATTEMPTS_LIMIT = 500
DIFFICULTY_SOURCE = "recomputed_from_attempts_up_to_session_end"


def _aware(value) -> datetime | None:
    """Normalize naive (PyMongo) and aware datetimes to aware UTC."""
    if not isinstance(value, datetime):
        return None
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


def _attempt_time(document: dict) -> datetime | None:
    return _aware(document.get("evaluated_at") or document.get("created_at"))


def load_session_documents(sessions_collection, user_id: str) -> list[dict]:
    """All sessions for this user, chronological (session_number asc,
    then start time). Unknown user -> []."""
    cursor = sessions_collection.find({"user_id": user_id})
    documents = list(cursor)

    def sort_key(doc):
        number = doc.get("session_number")
        started = _aware(doc.get("started_at") or doc.get("created_at"))
        return (
            number if isinstance(number, int) else 999_999,
            started.timestamp() if started else 0,
        )

    return sorted(documents, key=sort_key)


def find_session_document(sessions_collection, user_id: str, session_number: int) -> dict | None:
    return sessions_collection.find_one({"user_id": user_id, "session_number": session_number})


def load_user_assessments(assessments_collection, user_id: str, limit: int = ALL_ATTEMPTS_LIMIT) -> list[dict]:
    """Newest attempts for this user only (for point-in-time difficulty)."""
    cursor = assessments_collection.find({"user_id": user_id})
    cursor = cursor.sort("evaluated_at", -1).limit(limit)
    return list(cursor)


def _distinct_in_order(values) -> list[str]:
    seen: list[str] = []
    for value in values:
        text = (value or "").strip() if isinstance(value, str) else value
        if text and text not in seen:
            seen.append(text)
    return seen


def _percent_text(value) -> str:
    return "n/a" if value is None else f"{value:.0f}%"


def _difficulty_at(session_doc: dict, assessments: list[dict]) -> dict:
    """Phase 12 recommendation recomputed from attempts up to session end."""
    cutoff = _aware(session_doc.get("last_activity_at") or session_doc.get("started_at")
                    or session_doc.get("created_at"))
    if cutoff is None:
        subset = []
    else:
        subset = [doc for doc in assessments
                  if (when := _attempt_time(doc)) is not None and when <= cutoff]
    result = compute_recommendations(None, None, subset, [])
    return {
        "sufficient_data": result["sufficient_data"],
        "recommended_difficulty": result["recommended_difficulty"],
        "reason": result["difficulty_reason"],
        "attempts_reviewed": result["attempts_reviewed"],
        "average_score_percent": result["average_score_percent"],
        "source": DIFFICULTY_SOURCE,
    }


def build_session_detail(
    session_doc: dict,
    messages_collection,
    feedback_collection,
    user_assessments: list[dict],
) -> dict:
    """Enrich one stored session document with its linked real activity."""
    user_id = session_doc.get("user_id", "")
    session_id = session_doc.get("session_id", "")
    snapshot = session_doc.get("preferences_snapshot") or {}

    # --- feedback submitted during this session (linked by session_id) -----
    feedback_cursor = feedback_collection.find({"user_id": user_id, "session_id": session_id})
    feedback_cursor = feedback_cursor.sort("created_at", 1)
    feedback_docs = list(feedback_cursor)
    ratings = [int(d.get("rating") or 0) for d in feedback_docs if d.get("rating")]
    feedback_summary = {
        "count": len(feedback_docs),
        "average_rating": round(sum(ratings) / len(ratings), 1) if ratings else None,
        "entries": [{
            "feedback_id": d.get("feedback_id", ""),
            "category": d.get("category", ""),
            "rating": int(d.get("rating") or 0),
            "comment": d.get("comment", "") or "",
            "topic": d.get("topic", "") or "",
            "created_at": d.get("created_at"),
        } for d in feedback_docs],
    }

    # --- attempts linked to this session -------------------------------------
    linked = [d for d in user_assessments if d.get("session_id") == session_id]
    percents = [p for p in (score_percent(d) for d in linked) if p is not None]
    assessments_summary = {
        "attempts": len(linked),
        "average_percent": round(sum(percents) / len(percents), 1) if percents else None,
        "correct_attempts": sum(1 for d in linked if d.get("is_correct")),
        "incorrect_attempts": sum(1 for d in linked if not d.get("is_correct")),
        "topics": _distinct_in_order(d.get("topic") for d in linked),
        "difficulties": _distinct_in_order(d.get("difficulty") for d in linked),
    }

    # --- messages in this session ---------------------------------------------
    message_cursor = messages_collection.find({"user_id": user_id, "session_id": session_id})
    message_count = len(list(message_cursor))

    style = snapshot.get("explanation_style") or None
    return {
        "user_id": user_id,
        "session_id": session_id,
        "session_number": session_doc.get("session_number") or 0,
        "started_at": session_doc.get("started_at") or session_doc.get("created_at"),
        "ended_at": session_doc.get("ended_at"),
        "last_activity_at": session_doc.get("last_activity_at"),
        "goal_text": session_doc.get("goal_text", "") or "",
        "summary": session_doc.get("summary", "") or "",
        "topics_covered": list(session_doc.get("topics_covered") or []),
        "message_count": message_count,
        "explanation_style": style,
        "adaptive_guidance": list(snapshot.get("adaptive_guidance") or []),
        "recommended_difficulty": _difficulty_at(session_doc, user_assessments),
        "feedback": feedback_summary,
        "assessments": assessments_summary,
    }


def build_sessions_for_user(sessions_collection, messages_collection, feedback_collection,
                            assessments_collection, user_id: str) -> dict:
    """Chronological enriched session list (empty for unknown users)."""
    documents = load_session_documents(sessions_collection, user_id)
    assessments = load_user_assessments(assessments_collection, user_id) if documents else []
    sessions = [build_session_detail(d, messages_collection, feedback_collection, assessments)
                for d in documents]
    return {"user_id": user_id, "count": len(sessions), "sessions": sessions}


def _describe_changes(a: dict, b: dict) -> list[str]:
    """Factual differences between two session details.

    Every line cites stored evidence (snapshot values, feedback counts /
    comments, linked-attempt averages). No improvement is claimed: score
    lines state both averages with their attempt counts and let the
    reader judge.
    """
    changes: list[str] = []
    num_a, num_b = a["session_number"], b["session_number"]

    if a.get("explanation_style") and b.get("explanation_style") \
            and a["explanation_style"] != b["explanation_style"]:
        changes.append(
            f"Explanation style changed from '{a['explanation_style']}' in Session {num_a} "
            f"to '{b['explanation_style']}' in Session {num_b} (recorded in each session's snapshot)."
        )

    guidance_a = list(a.get("adaptive_guidance") or [])
    guidance_b = list(b.get("adaptive_guidance") or [])
    new_guidance = [line for line in guidance_b if line not in guidance_a]
    if new_guidance and not guidance_a:
        changes.append(
            f"Adaptive guidance appeared in Session {num_b} (none was recorded in Session {num_a}): "
            + " ".join(new_guidance)
        )
    elif new_guidance:
        changes.append(f"New adaptive guidance in Session {num_b}: " + " ".join(new_guidance))
    elif guidance_a and not guidance_b:
        changes.append(
            f"Adaptive guidance recorded in Session {num_a} is not present in Session {num_b}'s snapshot."
        )

    diff_a = a.get("recommended_difficulty") or {}
    diff_b = b.get("recommended_difficulty") or {}
    if diff_a.get("sufficient_data") and diff_b.get("sufficient_data") \
            and diff_a.get("recommended_difficulty") != diff_b.get("recommended_difficulty"):
        changes.append(
            f"Recommended difficulty changed from {diff_a['recommended_difficulty']} at Session {num_a} "
            f"to {diff_b['recommended_difficulty']} at Session {num_b}, recomputed from attempts "
            f"up to each session (averages {_percent_text(diff_a.get('average_score_percent'))} over "
            f"{diff_a.get('attempts_reviewed')} attempts vs {_percent_text(diff_b.get('average_score_percent'))} "
            f"over {diff_b.get('attempts_reviewed')})."
        )

    fb_a, fb_b = a.get("feedback") or {}, b.get("feedback") or {}
    if fb_a.get("count", 0) != fb_b.get("count", 0):
        changes.append(
            f"Feedback submitted during the session: {fb_a.get('count', 0)} entr"
            f"{'y' if fb_a.get('count', 0) == 1 else 'ies'} in Session {num_a} vs "
            f"{fb_b.get('count', 0)} in Session {num_b}."
        )
    for entry in (fb_b.get("entries") or [])[:2]:
        if entry.get("comment"):
            changes.append(
                f'Session {num_b} feedback evidence: "{entry["comment"]}" (rating {entry["rating"]}/5).'
            )

    as_a, as_b = a.get("assessments") or {}, b.get("assessments") or {}
    if as_a.get("average_percent") is not None and as_b.get("average_percent") is not None:
        changes.append(
            f"Average score in attempts linked to the session: {_percent_text(as_a['average_percent'])} "
            f"({as_a.get('attempts', 0)} attempts) in Session {num_a} vs "
            f"{_percent_text(as_b['average_percent'])} ({as_b.get('attempts', 0)} attempts) in Session {num_b}."
        )
    new_topics = [t for t in (as_b.get("topics") or []) if t not in (as_a.get("topics") or [])]
    if new_topics:
        changes.append(
            f"Topics practised in Session {num_b} that were not practised in Session {num_a}: "
            + ", ".join(new_topics) + "."
        )
    return changes


def build_comparison(sessions_collection, messages_collection, feedback_collection,
                     assessments_collection, user_id: str,
                     first_number: int = 1, second_number: int = 5) -> dict:
    """Compare two sessions of the same user; missing ones are named, never invented."""
    doc_a = find_session_document(sessions_collection, user_id, first_number)
    doc_b = find_session_document(sessions_collection, user_id, second_number)

    missing: list[str] = []
    if doc_a is None:
        missing.append(f"Session {first_number} was not found for this user.")
    if doc_b is None:
        missing.append(f"Session {second_number} was not found for this user.")

    detail_a = detail_b = None
    changes: list[str] = []
    if doc_a is not None or doc_b is not None:
        assessments = load_user_assessments(assessments_collection, user_id)
        if doc_a is not None:
            detail_a = build_session_detail(doc_a, messages_collection, feedback_collection, assessments)
        if doc_b is not None:
            detail_b = build_session_detail(doc_b, messages_collection, feedback_collection, assessments)
    if detail_a is not None and detail_b is not None:
        changes = _describe_changes(detail_a, detail_b)
        if not changes:
            changes = ["No differences were recorded between these two sessions in the stored fields compared."]

    return {
        "user_id": user_id,
        "first_session_number": first_number,
        "second_session_number": second_number,
        "available": detail_a is not None and detail_b is not None,
        "missing_sessions": missing,
        "session_a": detail_a,
        "session_b": detail_b,
        "changes": changes,
    }
