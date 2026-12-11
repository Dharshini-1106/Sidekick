import { useCallback, useEffect, useState } from "react";
import { History, RefreshCw } from "lucide-react";
import { useAuth } from "../context/AuthContext.jsx";
import {
  compareSessions,
  getSessionDetail,
  getSessionHistory,
} from "../services/api.js";

// Session history + Session 1 vs Session 5 comparison (Phase 13).
// Everything shown comes from the student's real stored documents.
// Missing evidence is labelled "Unavailable" — no sample rows, no
// invented scores, no claimed improvement percentages.
const DIFFICULTY_PILLS = { easy: "pill-blue", medium: "pill-amber", hard: "pill-green" };

function capitalize(text) {
  return text ? text.charAt(0).toUpperCase() + text.slice(1) : text;
}

function formatDate(value) {
  if (!value) return "Unavailable";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "Unavailable" : date.toLocaleString();
}

function difficultyText(session) {
  const rd = session?.recommended_difficulty;
  if (rd?.sufficient_data && rd.recommended_difficulty) return capitalize(rd.recommended_difficulty);
  return "Unavailable — not enough attempts by then";
}

function assessmentText(session) {
  const a = session?.assessments;
  if (!a || a.attempts === 0) return "No attempts linked to this session";
  if (a.average_percent == null) return `${a.attempts} attempt(s), unscored`;
  return `${Math.round(a.average_percent)}% average · ${a.attempts} attempt(s) · ${a.correct_attempts} correct`;
}

function feedbackText(session) {
  const f = session?.feedback;
  if (!f || f.count === 0) return "No feedback submitted during this session";
  return `${f.count} submitted${f.average_rating != null ? ` · average rating ${f.average_rating}/5` : ""}`;
}

function guidanceLines(session) {
  return session?.adaptive_guidance?.length > 0
    ? session.adaptive_guidance
    : ["None recorded for this session"];
}

function teachingStyleText(session) {
  const style = session?.explanation_style || "Unavailable";
  const guidance = session?.adaptive_guidance?.length > 0
    ? session.adaptive_guidance.join(" ")
    : "no adaptive guidance recorded";
  return `${style} · ${guidance}`;
}

function stars(rating) {
  return "★".repeat(rating) + "☆".repeat(Math.max(0, 5 - rating));
}

export default function SessionHistoryPage() {
  const { userId } = useAuth();
  const [sessions, setSessions] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [expanded, setExpanded] = useState({});
  const [details, setDetails] = useState({});
  const [firstNum, setFirstNum] = useState(1);
  const [secondNum, setSecondNum] = useState(5);
  const [comparison, setComparison] = useState(null);
  const [comparisonError, setComparisonError] = useState("");

  const loadHistory = useCallback(async () => {
    setError("");
    try {
      const data = await getSessionHistory(userId);
      setSessions(data.sessions || []);
      return data.sessions || [];
    } catch (err) {
      setError(err.message || "Could not load your session history.");
      return [];
    } finally {
      setLoading(false);
    }
  }, []);

  const loadComparison = useCallback(async () => {
    setComparisonError("");
    try {
      setComparison(await compareSessions(userId, firstNum, secondNum));
    } catch (err) {
      setComparisonError(err.message || "Could not load the session comparison.");
    }
  }, [firstNum, secondNum]);

  useEffect(() => {
    loadHistory();
  }, [loadHistory]);

  useEffect(() => {
    loadComparison();
  }, [loadComparison]);

  async function toggleDetail(sessionNumber) {
    const isOpen = !!expanded[sessionNumber];
    setExpanded((prev) => ({ ...prev, [sessionNumber]: !isOpen }));
    if (!isOpen && !details[sessionNumber]) {
      try {
        const detail = await getSessionDetail(userId, sessionNumber);
        setDetails((prev) => ({ ...prev, [sessionNumber]: detail }));
      } catch (err) {
        setError(err.message || "Could not load session details.");
      }
    }
  }

  const sessionOptions = sessions.map((s) => s.session_number);
  const compareRows = comparison?.available
    ? [
        ["Explanation preference", (s) => s.explanation_style || "Unavailable"],
        ["Teaching style", (s) => teachingStyleText(s)],
        ["Topics studied", (s) => (s.topics_covered?.length ? s.topics_covered.join(", ") : "Unavailable")],
        ["Topics practised", (s) => (s.assessments?.topics?.length ? s.assessments.topics.join(", ") : "Unavailable — no linked attempts")],
        ["Assessment performance", (s) => assessmentText(s)],
        ["Recommended difficulty", (s) => difficultyText(s)],
        ["Feedback", (s) => feedbackText(s)],
        ["Adaptive guidance", (s) => guidanceLines(s).join(" ")],
      ]
    : [];

  return (
    <main className="page">
      <div className="page-head">
        <h2>
          <History size={24} aria-hidden /> Session History
        </h2>
        <p>
          Your real saved sessions, shown in order, with the feedback and practice linked to each
          one. Session 1 vs Session 5 below compares what PrepMate actually recorded at the start
          and later.
        </p>
      </div>

      {error && (
        <div className="notice notice-error" role="alert" style={{ marginBottom: 12 }}>
          <p>{error}</p>
        </div>
      )}

      {loading ? (
        <section className="card" aria-label="Session history">
          <p style={{ color: "var(--muted)" }}>Loading your saved sessions…</p>
        </section>
      ) : sessions.length === 0 ? (
        <section className="card" aria-label="Session history">
          <h3>No sessions yet</h3>
          <p style={{ color: "var(--muted)", marginTop: 6 }}>
            You have no saved assistant sessions. Start a conversation on the Assistant page —
            each conversation is saved here with its topics, feedback and practice.
          </p>
        </section>
      ) : (
        <section className="card" aria-label="Session timeline">
          <h3>
            Your sessions ({sessions.length}){" "}
            <button
              type="button"
              className="btn btn-secondary"
              style={{ float: "right" }}
              onClick={() => { loadHistory(); loadComparison(); }}
            >
              <RefreshCw size={15} /> Refresh
            </button>
          </h3>
          {sessions.map((session) => {
            const detail = details[session.session_number] || session;
            const rd = detail.recommended_difficulty;
            return (
              <div className="history-item" key={session.session_id || session.session_number}>
                <p style={{ display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" }}>
                  <span className="pill pill-blue">Session {session.session_number}</span>
                  <span style={{ color: "var(--muted)", fontSize: "0.88rem" }}>
                    {formatDate(session.started_at)}
                  </span>
                  {rd?.sufficient_data && rd.recommended_difficulty ? (
                    <span className={`pill ${DIFFICULTY_PILLS[rd.recommended_difficulty] || "pill-grey"}`}>
                      {capitalize(rd.recommended_difficulty)} recommended
                    </span>
                  ) : (
                    <span className="pill pill-grey">Difficulty: unavailable</span>
                  )}
                </p>
                <p style={{ marginTop: 6 }}>
                  <strong>Topics studied: </strong>
                  {session.topics_covered?.length ? session.topics_covered.join(", ") : "None recorded"}
                </p>
                <p style={{ color: "var(--muted)", fontSize: "0.9rem", marginTop: 4 }}>
                  {session.message_count} message(s) · {assessmentText(session)} · {feedbackText(session)}
                </p>
                <button
                  type="button"
                  className="btn btn-secondary"
                  style={{ marginTop: 8 }}
                  onClick={() => toggleDetail(session.session_number)}
                >
                  {expanded[session.session_number] ? "Hide details" : "View details"}
                </button>

                {expanded[session.session_number] && (
                  <div style={{ marginTop: 10 }}>
                    <p>
                      <strong>Explanation style recorded: </strong>
                      {detail.explanation_style || "Unavailable"}
                    </p>
                    <p style={{ marginTop: 4 }}>
                      <strong>Recommended difficulty then: </strong>
                      {difficultyText(detail)}
                      {rd?.sufficient_data ? ` — ${rd.reason}` : ""}
                    </p>
                    <p style={{ marginTop: 4 }}>
                      <strong>Adaptive guidance used: </strong>
                    </p>
                    <ul style={{ paddingLeft: 18, color: "var(--muted)" }}>
                      {guidanceLines(detail).map((line, i) => (
                        <li key={i}>{line}</li>
                      ))}
                    </ul>
                    <p style={{ marginTop: 6 }}>
                      <strong>Practice in this session: </strong>
                      {assessmentText(detail)}
                      {detail.assessments?.topics?.length > 0
                        ? ` · topics: ${detail.assessments.topics.join(", ")}`
                        : ""}
                    </p>
                    <p style={{ marginTop: 6 }}>
                      <strong>Feedback in this session: </strong>
                      {feedbackText(detail)}
                    </p>
                    {detail.feedback?.entries?.length > 0 && (
                      <ul style={{ paddingLeft: 18, color: "var(--muted)" }}>
                        {detail.feedback.entries.map((entry) => (
                          <li key={entry.feedback_id || entry.created_at}>
                            <span aria-label={`Rated ${entry.rating} of 5`}>{stars(entry.rating)}</span>{" "}
                            {entry.topic ? `· ${entry.topic} ` : ""}
                            {entry.comment ? `· “${entry.comment}”` : ""}
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </section>
      )}

      <div style={{ height: 16 }} />

      {/* ---------------------------------------------------- Session 1 vs 5 */}
      <section className="card" aria-label="Session comparison">
        <h3>Session {firstNum} vs Session {secondNum} — what actually changed</h3>
        <p style={{ color: "var(--muted)", marginTop: 6 }}>
          Compared from your stored session snapshots, feedback and practice attempts.
          If a session or a field does not exist, it says so instead of showing invented progress.
        </p>

        <div className="form-grid" style={{ marginTop: 12 }}>
          <label className="field">
            First session
            <select value={firstNum} onChange={(e) => setFirstNum(Number(e.target.value))}>
              {(sessionOptions.length ? sessionOptions : [1]).map((n) => (
                <option key={n} value={n}>Session {n}</option>
              ))}
            </select>
          </label>
          <label className="field">
            Second session
            <select value={secondNum} onChange={(e) => setSecondNum(Number(e.target.value))}>
              {(sessionOptions.length ? sessionOptions : [5]).map((n) => (
                <option key={n} value={n}>Session {n}</option>
              ))}
            </select>
          </label>
        </div>

        {comparisonError && (
          <div className="notice notice-error" role="alert" style={{ marginTop: 12 }}>
            <p>{comparisonError}</p>
          </div>
        )}

        {comparison && !comparison.available && (
          <div className="notice" role="status" style={{ marginTop: 12 }}>
            <p>
              <strong>Comparison not available yet.</strong>{" "}
              {comparison.missing_sessions?.join(" ")}{" "}
              Sessions are created by chatting on the Assistant page (“New conversation” starts a
              new one). Once you have sessions {firstNum} and {secondNum}, the comparison appears here.
            </p>
          </div>
        )}

        {comparison?.available && (
          <>
            <div className="table-wrap" style={{ marginTop: 14 }}>
              <table>
                <thead>
                  <tr>
                    <th>Feature</th>
                    <th>Session {comparison.session_a.session_number}</th>
                    <th>Session {comparison.session_b.session_number}</th>
                  </tr>
                </thead>
                <tbody>
                  {compareRows.map(([label, format]) => (
                    <tr key={label}>
                      <td><strong>{label}</strong></td>
                      <td>{format(comparison.session_a)}</td>
                      <td>{format(comparison.session_b)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <h4 style={{ marginTop: 16 }}>What changed — and the stored evidence behind it</h4>
            {comparison.changes?.length > 0 ? (
              <ul style={{ paddingLeft: 18, color: "var(--muted)", marginTop: 6 }}>
                {comparison.changes.map((change, i) => (
                  <li key={i} style={{ marginBottom: 4 }}>{change}</li>
                ))}
              </ul>
            ) : (
              <p style={{ color: "var(--muted)", marginTop: 6 }}>
                No differences were recorded between these two sessions.
              </p>
            )}
            <p style={{ fontSize: "0.82rem", color: "var(--muted)", marginTop: 10 }}>
              Recommended difficulty is recomputed from your real practice attempts up to each
              session (the same adaptive rules as the Practice page), and is shown only when at least 3 attempts existed by then.
            </p>
          </>
        )}
      </section>
    </main>
  );
}
