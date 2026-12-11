import { useState } from "react";
import { Send, Star } from "lucide-react";
import { useAuth } from "../context/AuthContext.jsx";
import { submitFeedback } from "../services/api.js";

// Shared feedback form (Phase 11) used on the Assistant and Practice pages.
// Parents configure which categories are offered; difficulty-note and
// more-practice fields appear contextually. On success the parent is
// notified via onSubmitted so memory/feedback displays can reload.
export const FEEDBACK_CATEGORY_LABELS = {
  explanation: "Explanation",
  practice_difficulty: "Practice difficulty",
  practice_evaluation: "Practice evaluation",
  overall_experience: "Overall experience",
};

export default function FeedbackForm({
  title = "Share feedback",
  categories,
  fixedCategory = null,
  initialTopic = "",
  // Phase 13: when the parent knows the current assistant session, the
  // feedback is linked to it so session history can show it per session.
  sessionId = null,
  onSubmitted = null,
}) {
  const { userId } = useAuth();
  const [category, setCategory] = useState(fixedCategory || categories[0].value);
  const [rating, setRating] = useState(0);
  const [comment, setComment] = useState("");
  const [topic, setTopic] = useState(initialTopic);
  const [difficultyNote, setDifficultyNote] = useState("");
  const [wantsMorePractice, setWantsMorePractice] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  // Keep the topic field in sync when a parent learns a new topic (e.g.
  // the assistant's last detected topic) and the student hasn't typed yet.
  const [lastInitialTopic, setLastInitialTopic] = useState(initialTopic);
  if (initialTopic !== lastInitialTopic) {
    setLastInitialTopic(initialTopic);
    if (!topic) setTopic(initialTopic);
  }

  async function handleSubmit(e) {
    e.preventDefault();
    if (submitting) return;
    if (!rating) {
      setError("Please choose a rating from 1 to 5 first.");
      return;
    }
    setError("");
    setSuccess("");
    setSubmitting(true);
    try {
      await submitFeedback(userId, {
        category,
        rating,
        comment: comment.trim(),
        topic: topic.trim(),
        session_id: sessionId || null,
        difficulty_note:
          category === "practice_difficulty" && difficultyNote ? difficultyNote : null,
        wants_more_practice: wantsMorePractice || null,
      });
      setSuccess(
        "Thanks — feedback saved. PrepMate recomputed your learning preferences and memory from it below."
      );
      setRating(0);
      setComment("");
      if (onSubmitted) onSubmitted();
    } catch (err) {
      setError(err.message || "Could not save your feedback. Please try again.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <section className="card" aria-label={title}>
      <h3>{title}</h3>
      <p style={{ color: "var(--muted)" }}>
        Your feedback is saved and used to learn how you prefer to be taught
        (for example, simpler or step-by-step explanations). One comment alone
        never locks in a preference — patterns across your feedback do.
      </p>
      <form onSubmit={handleSubmit}>
        <div className="form-grid">
          {!fixedCategory && (
            <label className="field">
              Feedback about
              <select
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                disabled={submitting}
              >
                {categories.map((c) => (
                  <option key={c.value} value={c.value}>
                    {c.label}
                  </option>
                ))}
              </select>
            </label>
          )}
          <label className="field">
            Topic (optional)
            <input
              type="text"
              value={topic}
              onChange={(e) => setTopic(e.target.value)}
              disabled={submitting}
              maxLength={100}
              placeholder="e.g. SQL JOINs"
            />
          </label>
          {category === "practice_difficulty" && (
            <label className="field">
              How did the difficulty feel?
              <select
                value={difficultyNote}
                onChange={(e) => setDifficultyNote(e.target.value)}
                disabled={submitting}
              >
                <option value="">Choose…</option>
                <option value="too_easy">Too easy</option>
                <option value="just_right">Just right</option>
                <option value="too_hard">Too hard</option>
              </select>
            </label>
          )}
        </div>

        <div style={{ marginTop: 14 }}>
          <strong style={{ fontSize: "0.92rem" }}>Your rating *</strong>
          <div className="rating-row" role="radiogroup" aria-label="Rating 1 to 5">
            {[1, 2, 3, 4, 5].map((n) => (
              <button
                key={n}
                type="button"
                role="radio"
                aria-checked={rating === n}
                className={`rating-btn ${rating === n ? "selected" : ""}`}
                disabled={submitting}
                onClick={() => setRating(n)}
              >
                <Star size={15} aria-hidden /> {n}
              </button>
            ))}
          </div>
        </div>

        <label className="field" style={{ marginTop: 14 }}>
          Comment (optional)
          <textarea
            value={comment}
            onChange={(e) => setComment(e.target.value)}
            disabled={submitting}
            maxLength={1000}
            rows={3}
            placeholder="e.g. Please explain in simple words with more examples…"
          />
        </label>
        <p style={{ fontSize: "0.8rem", color: "var(--muted)" }}>
          {comment.length}/1000 characters
        </p>

        <label style={{ display: "flex", gap: 8, alignItems: "center", marginTop: 8 }}>
          <input
            type="checkbox"
            checked={wantsMorePractice}
            onChange={(e) => setWantsMorePractice(e.target.checked)}
            disabled={submitting}
          />
          I want more practice questions
        </label>

        {error && (
          <div className="notice notice-error" role="alert" style={{ marginTop: 12 }}>
            <p>{error}</p>
          </div>
        )}
        {success && (
          <div className="notice notice-success" role="status" style={{ marginTop: 12 }}>
            <p>{success}</p>
          </div>
        )}

        <button type="submit" className="btn" disabled={submitting} style={{ marginTop: 14 }}>
          <Send size={16} /> {submitting ? "Saving…" : "Submit feedback"}
        </button>
      </form>
    </section>
  );
}
