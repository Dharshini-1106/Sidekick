import { useCallback, useEffect, useState } from "react";
import { Target } from "lucide-react";
import { useAuth } from "../context/AuthContext.jsx";
import { getAdaptiveRecommendations } from "../services/api.js";

// Adaptive Learning display (Phase 12): shows ONLY recommendations the
// backend computed from this student's real saved feedback + practice
// attempts, with the evidence behind each one. When history is too thin
// it honestly says so. `refreshKey` reloads after new feedback/attempts.
const DIFFICULTY_PILLS = { easy: "pill-blue", medium: "pill-amber", hard: "pill-green" };
const PRIORITY_PILLS = { high: "pill-amber", medium: "pill-blue", low: "pill-grey" };
const PRIORITY_LABELS = { high: "High priority", medium: "Medium priority", low: "Low priority" };

function capitalize(text) {
  return text ? text.charAt(0).toUpperCase() + text.slice(1) : text;
}

function evidenceLine(evidence) {
  if (!evidence) return "";
  if (evidence.attempts > 0) {
    const avg = evidence.average_percent == null ? "n/a" : `${Math.round(evidence.average_percent)}%`;
    let line = `${evidence.attempts} attempts · average ${avg} · ${evidence.incorrect_attempts} incorrect`;
    if (evidence.feedback_reports > 0) line += ` · also reported difficult in ${evidence.feedback_reports} feedback entries`;
    return line;
  }
  return `Reported as difficult in ${evidence.feedback_reports} feedback entries`;
}

export default function AdaptiveLearning({ refreshKey = 0 }) {
  const { userId } = useAuth();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setError("");
    try {
      setData(await getAdaptiveRecommendations(userId));
    } catch (err) {
      setError(err.message || "Could not load adaptive recommendations.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load, refreshKey]);

  if (loading) {
    return (
      <section className="card" aria-label="Adaptive learning">
        <h3>
          <Target size={18} aria-hidden /> Adaptive Learning
        </h3>
        <p style={{ color: "var(--muted)" }}>Analysing your feedback and practice attempts…</p>
      </section>
    );
  }

  return (
    <section className="card" aria-label="Adaptive learning">
      <h3>
        <Target size={18} aria-hidden /> Adaptive Learning{" "}
        {data?.sufficient_data ? (
          <span className="pill pill-green">Based on your real attempts</span>
        ) : (
          <span className="pill pill-grey">Not enough data yet</span>
        )}
      </h3>

      {error && (
        <div className="notice notice-error" role="alert" style={{ marginBottom: 12 }}>
          <p>{error}</p>
        </div>
      )}

      {data && (
        <>
          {/* ------------------------------------------------ recommended difficulty */}
          {data.sufficient_data && data.recommended_difficulty ? (
            <>
              <p style={{ marginTop: 8 }}>
                <strong>Recommended difficulty: </strong>
                <span className={`pill ${DIFFICULTY_PILLS[data.recommended_difficulty] || "pill-grey"}`}>
                  {capitalize(data.recommended_difficulty)}
                </span>
              </p>
              <p style={{ color: "var(--muted)", marginTop: 6 }}>{data.difficulty_reason}</p>
              <p style={{ fontSize: "0.85rem", color: "var(--muted)", marginTop: 6 }}>
                Evidence: last {data.attempts_reviewed} attempts
                {data.average_score_percent != null
                  ? ` · average ${Math.round(data.average_score_percent)}%`
                  : ""}
                {" · "}trend: {data.score_trend}
                {data.level_attempts && Object.keys(data.level_attempts).length > 0
                  ? ` · levels attempted: ${Object.entries(data.level_attempts)
                      .map(([level, n]) => `${capitalize(level)} ×${n}`)
                      .join(", ")}`
                  : ""}
              </p>
            </>
          ) : (
            <p style={{ marginTop: 8 }}>
              <strong>Recommended difficulty: </strong>
              <span className="pill pill-grey">Not enough data yet</span>
              <span style={{ display: "block", color: "var(--muted)", marginTop: 6 }}>
                {data?.difficulty_reason}
              </span>
            </p>
          )}

          {/* ------------------------------------------------------ teaching guidance */}
          {data.confirmed_preferences?.length > 0 && (
            <p style={{ marginTop: 12 }}>
              <strong>Your confirmed learning preferences: </strong>
              {data.confirmed_preferences.map((label) => (
                <span key={label} className="pill pill-blue" style={{ marginRight: 6 }}>
                  {label}
                </span>
              ))}
            </p>
          )}
          {data.teaching_recommendations?.length > 0 && (
            <>
              <h4 style={{ marginTop: 14 }}>How PrepMate will teach you</h4>
              <ul style={{ paddingLeft: 18, color: "var(--muted)" }}>
                {data.teaching_recommendations.map((line, i) => (
                  <li key={i} style={{ marginBottom: 4 }}>
                    {line}
                  </li>
                ))}
              </ul>
            </>
          )}

          {/* ------------------------------------------------------- topic focus */}
          {data.weak_topics?.length > 0 && (
            <p style={{ marginTop: 12 }}>
              <strong>Topics needing attention: </strong>
              {data.weak_topics.map((t) => (
                <span key={t} className="pill pill-amber" style={{ marginRight: 6 }}>
                  {t}
                </span>
              ))}
            </p>
          )}
          {data.topic_recommendations?.length > 0 && (
            <>
              <h4 style={{ marginTop: 14 }}>Recommended practice focus</h4>
              {data.topic_recommendations.map((rec) => (
                <div className="history-item" key={rec.topic}>
                  <p style={{ display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" }}>
                    <strong>{rec.topic}</strong>
                    <span className={`pill ${PRIORITY_PILLS[rec.priority] || "pill-grey"}`}>
                      {PRIORITY_LABELS[rec.priority] || rec.priority}
                    </span>
                  </p>
                  <p style={{ marginTop: 4 }}>{rec.action}</p>
                  <p style={{ color: "var(--muted)", fontSize: "0.88rem" }}>
                    {rec.reason} <em>Evidence: {evidenceLine(rec.evidence)}.</em>
                  </p>
                </div>
              ))}
            </>
          )}

          <p style={{ fontSize: "0.82rem", color: "var(--muted)", marginTop: 12 }}>
            Recommendations update automatically as you practise and give feedback.
            Your manual difficulty choice always overrides them.
          </p>
        </>
      )}
    </section>
  );
}
