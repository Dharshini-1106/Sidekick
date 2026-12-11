import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Award, Brain, Target, TrendingUp } from "lucide-react";
import StatCard from "../components/StatCard.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import {
  getAdaptiveRecommendations,
  getFeedback,
  getPracticeHistory,
  getSessionHistory,
} from "../services/api.js";

// Progress (final corrections): every value is calculated in this page
// from the logged-in student's REAL MongoDB records — practice attempts
// (backend-verified marks), feedback count, session count and adaptive
// weak topics. No hardcoded scores; empty states say so plainly.
function percent(awarded, possible) {
  return possible > 0 ? Math.round((awarded / possible) * 100) : null;
}

export default function ProgressPage() {
  const { userId } = useAuth();
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [results, setResults] = useState([]);
  const [sessionCount, setSessionCount] = useState(0);
  const [feedbackCount, setFeedbackCount] = useState(0);
  const [weakTopics, setWeakTopics] = useState([]);
  const [recommendedDifficulty, setRecommendedDifficulty] = useState(null);

  useEffect(() => {
    if (!userId) return undefined;
    let cancelled = false;
    (async () => {
      setLoading(true);
      setError("");
      const [historyRes, sessionsRes, feedbackRes, adaptiveRes] = await Promise.allSettled([
        getPracticeHistory(userId),
        getSessionHistory(userId),
        getFeedback(userId, 100),
        getAdaptiveRecommendations(userId),
      ]);
      if (cancelled) return;
      if (historyRes.status === "fulfilled") {
        setResults(historyRes.value.results || []);
      } else {
        setError("Your progress could not be loaded. Please refresh the page.");
      }
      if (sessionsRes.status === "fulfilled") setSessionCount(sessionsRes.value.count || 0);
      if (feedbackRes.status === "fulfilled") setFeedbackCount(feedbackRes.value.count || 0);
      if (adaptiveRes.status === "fulfilled") {
        setWeakTopics(adaptiveRes.value.weak_topics || []);
        setRecommendedDifficulty(adaptiveRes.value.recommended_difficulty || null);
      }
      setLoading(false);
    })();
    return () => {
      cancelled = true;
    };
  }, [userId]);

  const totalAwarded = results.reduce((s, r) => s + (r.marks_awarded || 0), 0);
  const totalPossible = results.reduce((s, r) => s + (r.max_marks || 0), 0);
  const overallAverage = percent(totalAwarded, totalPossible);
  const correctCount = results.filter((r) => r.is_correct).length;

  const byTopic = new Map();
  for (const r of results) {
    const entry = byTopic.get(r.topic) || { topic: r.topic, attempts: 0, correct: 0, awarded: 0, possible: 0 };
    entry.attempts += 1;
    if (r.is_correct) entry.correct += 1;
    entry.awarded += r.marks_awarded || 0;
    entry.possible += r.max_marks || 0;
    byTopic.set(r.topic, entry);
  }
  const topics = [...byTopic.values()].sort((a, b) => b.attempts - a.attempts);

  return (
    <main className="page">
      <div className="page-head">
        <h2>
          <TrendingUp size={24} aria-hidden /> Your Progress
        </h2>
        <p>
          Calculated from your real saved practice attempts, feedback and sessions in MongoDB.
          With no records yet, the values below honestly show zero — nothing is estimated.
        </p>
      </div>

      {error && (
        <div className="notice notice-error" role="alert" style={{ marginBottom: 16 }}>
          <p>{error}</p>
        </div>
      )}

      <div className="grid grid-stats">
        <StatCard
          icon={Target}
          value={loading ? "…" : results.length}
          label="Practice attempts"
          note={results.length ? `${correctCount} marked correct` : "No attempts yet"}
        />
        <StatCard
          icon={Award}
          value={loading ? "…" : overallAverage != null ? `${overallAverage}%` : "No attempts"}
          label="Average score"
          note={overallAverage != null ? "Backend-verified marks" : "Appears after evaluated answers"}
        />
        <StatCard
          icon={Brain}
          value={loading ? "…" : feedbackCount}
          label="Feedback submitted"
          note={feedbackCount ? "Your ratings + comments" : "Share feedback on Assistant/Practice"}
        />
        <StatCard
          icon={TrendingUp}
          value={loading ? "…" : sessionCount}
          label="Assistant sessions"
          note={sessionCount ? "Saved conversations" : "Start a chat on the Assistant page"}
        />
      </div>

      <div style={{ height: 16 }} />

      {loading ? (
        <section className="card" aria-label="Topic progress">
          <p style={{ color: "var(--muted)" }}>Calculating your progress from saved records…</p>
        </section>
      ) : topics.length === 0 ? (
        <section className="card" aria-label="Topic progress">
          <h3>No practice progress yet</h3>
          <p style={{ color: "var(--muted)", marginTop: 6 }}>
            You have no evaluated practice attempts, so there is no topic performance to show.
            Generate a practice set, submit your answers, and this page will break down your
            real score topic by topic.{" "}
            <Link to="/practice">Go to Practice</Link>
          </p>
        </section>
      ) : (
        <section className="card" aria-label="Topic progress">
          <h3>Performance by topic ({topics.length} topic(s) practised)</h3>
          <div className="table-wrap" style={{ marginTop: 10 }}>
            <table>
              <thead>
                <tr>
                  <th>Topic</th>
                  <th>Attempts</th>
                  <th>Correct</th>
                  <th>Average score</th>
                </tr>
              </thead>
              <tbody>
                {topics.map((t) => (
                  <tr key={t.topic}>
                    <td><strong>{t.topic}</strong></td>
                    <td>{t.attempts}</td>
                    <td>{t.correct}</td>
                    <td>{percent(t.awarded, t.possible) ?? "—"}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      <div style={{ height: 16 }} />
      <section className="card" aria-label="Focus areas">
        <h3>Focus areas</h3>
        {loading ? (
          <p style={{ color: "var(--muted)", marginTop: 6 }}>Loading…</p>
        ) : weakTopics.length > 0 ? (
          <>
            <p style={{ color: "var(--muted)", marginTop: 6 }}>
              Calculated by Adaptive Learning from your attempts and feedback
              {recommendedDifficulty ? ` — recommended difficulty: ${recommendedDifficulty}` : ""}:
            </p>
            <p style={{ marginTop: 10 }}>
              {weakTopics.map((topic) => (
                <span key={topic} className="pill pill-amber" style={{ marginRight: 6 }}>
                  {topic}
                </span>
              ))}
            </p>
          </>
        ) : (
          <p style={{ color: "var(--muted)", marginTop: 6 }}>
            No evidence-based weak topics yet. They appear here after at least 2 attempts on a
            topic scoring below 50%, or 2 feedback reports that a topic is difficult — PrepMate
            never guesses them.
          </p>
        )}
      </section>
    </main>
  );
}
