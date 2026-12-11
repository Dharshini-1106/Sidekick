import { useCallback, useEffect, useState } from "react";
import { Brain, RefreshCw, Star } from "lucide-react";
import { useAuth } from "../context/AuthContext.jsx";
import { getFeedback, getMemory, refreshMemory } from "../services/api.js";
import { FEEDBACK_CATEGORY_LABELS } from "./FeedbackForm.jsx";

// Saved-memory display (Phase 11): shows ONLY what the backend computed
// from this student's real saved feedback. Before any feedback exists it
// honestly says memory has not been built yet — nothing is fabricated.
// `refreshKey` lets a parent page trigger a reload after new feedback.
function stars(rating) {
  return "★".repeat(rating) + "☆".repeat(5 - rating);
}

export default function MemoryAndFeedback({ refreshKey = 0 }) {
  const { userId } = useAuth();
  const [memory, setMemory] = useState(null);
  const [feedback, setFeedback] = useState([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setError("");
    try {
      const [memoryData, feedbackData] = await Promise.all([
        getMemory(userId),
        getFeedback(userId, 20),
      ]);
      setMemory(memoryData);
      setFeedback(feedbackData.feedback || []);
    } catch (err) {
      setError(err.message || "Could not load your saved memory and feedback.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load, refreshKey]);

  async function handleRefresh() {
    if (refreshing) return;
    setRefreshing(true);
    setError("");
    try {
      await refreshMemory(userId);
      await load();
    } catch (err) {
      setError(err.message || "Could not refresh your memory. Please try again.");
    } finally {
      setRefreshing(false);
    }
  }

  if (loading) {
    return (
      <section className="card" aria-label="Learning memory">
        <h3>
          <Brain size={18} aria-hidden /> Your learning memory
        </h3>
        <p style={{ color: "var(--muted)" }}>Loading your saved memory and feedback…</p>
      </section>
    );
  }

  return (
    <section className="card" aria-label="Learning memory and feedback">
      <h3>
        <Brain size={18} aria-hidden /> Your learning memory{" "}
        {memory?.has_memory ? (
          <span className="pill pill-green">Built from your feedback</span>
        ) : (
          <span className="pill pill-grey">Not built yet</span>
        )}
        <button
          type="button"
          className="btn btn-secondary"
          style={{ float: "right" }}
          onClick={handleRefresh}
          disabled={refreshing}
        >
          <RefreshCw size={15} /> {refreshing ? "Refreshing…" : "Refresh from feedback"}
        </button>
      </h3>

      {error && (
        <div className="notice notice-error" role="alert" style={{ marginBottom: 12 }}>
          <p>{error}</p>
        </div>
      )}

      {!memory?.has_memory ? (
        <p style={{ color: "var(--muted)" }}>
          No saved memory yet. Submit feedback using the form above — once your
          feedback shows a clear pattern (for example, repeatedly asking for
          simpler explanations), PrepMate saves it here as a confirmed preference.
        </p>
      ) : (
        <>
          <p style={{ lineHeight: 1.55 }}>{memory.summary}</p>
          {memory.confirmed_preferences?.length > 0 && (
            <p style={{ marginTop: 10 }}>
              {memory.confirmed_preferences.map((label) => (
                <span key={label} className="pill pill-blue" style={{ marginRight: 6 }}>
                  {label}
                </span>
              ))}
            </p>
          )}
          {memory.difficult_topics?.length > 0 && (
            <p style={{ marginTop: 8 }}>
              <strong>Difficult topics (from your feedback): </strong>
              {memory.difficult_topics.map((t) => (
                <span key={t} className="pill pill-amber" style={{ marginRight: 6 }}>
                  {t}
                </span>
              ))}
            </p>
          )}
          {memory.observations?.length > 0 && (
            <ul style={{ marginTop: 10, paddingLeft: 18, color: "var(--muted)" }}>
              {memory.observations.map((obs, i) => (
                <li key={i} style={{ marginBottom: 4 }}>
                  {obs}
                </li>
              ))}
            </ul>
          )}
          <p style={{ fontSize: "0.85rem", color: "var(--muted)", marginTop: 10 }}>
            Based on {memory.feedback_count} feedback{" "}
            {memory.feedback_count === 1 ? "entry" : "entries"}
            {memory.updated_at
              ? ` · last updated ${String(memory.updated_at).slice(0, 10)}`
              : ""}
          </p>
        </>
      )}

      <h4 style={{ marginTop: 18 }}>Your recent feedback</h4>
      {feedback.length === 0 ? (
        <p style={{ color: "var(--muted)" }}>No feedback submitted yet.</p>
      ) : (
        feedback.map((item) => (
          <div className="history-item" key={item.feedback_id}>
            <p style={{ display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" }}>
              <span className="pill pill-blue">
                {FEEDBACK_CATEGORY_LABELS[item.category] || item.category}
              </span>
              <span className="feedback-stars" aria-label={`Rated ${item.rating} of 5`}>
                <Star size={13} aria-hidden /> {stars(item.rating)}
              </span>
              {item.topic && <span className="pill pill-grey">{item.topic}</span>}
              {item.difficulty_note && (
                <span className="pill pill-amber">
                  {item.difficulty_note.replace("_", " ")}
                </span>
              )}
              {item.wants_more_practice && (
                <span className="pill pill-green">Wants more practice</span>
              )}
              <span style={{ fontSize: "0.8rem", color: "var(--muted)" }}>
                {String(item.created_at).slice(0, 10)}
              </span>
            </p>
            {item.comment && <p style={{ marginTop: 4 }}>{item.comment}</p>}
          </div>
        ))
      )}
    </section>
  );
}
