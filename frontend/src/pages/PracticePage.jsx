import { useEffect, useState } from "react";
import { CheckCircle2, ChevronRight, History, RotateCcw, Send, Target, XCircle } from "lucide-react";
import { useAuth } from "../context/AuthContext.jsx";
import {
  generatePractice,
  getPracticeHistory,
  getSessionHistory,
  submitPracticeAnswer,
} from "../services/api.js";
import FeedbackForm from "../components/FeedbackForm.jsx";
import MemoryAndFeedback from "../components/MemoryAndFeedback.jsx";
import AdaptiveLearning from "../components/AdaptiveLearning.jsx";

// Practice & assessment (Phase 10): real backend integration.
// Questions are generated + saved by the backend (answers stay hidden
// until submission), each answer is evaluated (MCQ checked exactly,
// short answers judged by AI with backend-computed marks), and every
// attempt is saved and shown in the history below. Nothing is faked:
// load/generate/evaluate failures show honest error messages.

const TOPICS = [
  "Java",
  "Python",
  "SQL",
  "DSA",
  "Aptitude",
  "OOP",
  "DBMS",
  "Networking",
  "Operating Systems",
  "C++",
  "JavaScript",
  "HTML & CSS",
];

const DIFFICULTY_LABELS = { easy: "Easy", medium: "Medium", hard: "Hard" };
const TYPE_LABELS = { mcq: "MCQ", short_answer: "Short answer" };

function fmtMarks(n) {
  return Number.isInteger(n) ? String(n) : String(Math.round(n * 100) / 100);
}

export default function PracticePage() {
  const { userId } = useAuth();
  // Setup choices
  const [topic, setTopic] = useState("SQL");
  const [difficulty, setDifficulty] = useState("medium");
  const [questionType, setQuestionType] = useState("mcq");
  const [count, setCount] = useState(3);
  // Optional REAL session to link this practice set to (chosen by the
  // student from their own sessions). Empty = unlinked practice; the
  // backend never infers a session for attempts.
  const [linkSessionId, setLinkSessionId] = useState("");
  const [linkedSessions, setLinkedSessions] = useState([]);

  // Session state: "setup" -> "playing" -> "done"
  const [phase, setPhase] = useState("setup");
  const [questions, setQuestions] = useState([]);
  const [index, setIndex] = useState(0);
  const [selectedOption, setSelectedOption] = useState(null);
  const [shortAnswer, setShortAnswer] = useState("");
  const [lastResult, setLastResult] = useState(null);
  const [results, setResults] = useState([]);

  const [generating, setGenerating] = useState(false);
  const [evaluating, setEvaluating] = useState(false);
  const [error, setError] = useState("");

  // History
  const [history, setHistory] = useState([]);
  const [historyLoading, setHistoryLoading] = useState(true);
  const [historyError, setHistoryError] = useState("");
  // Phase 11: reload trigger for the memory/feedback display after submitting
  const [memoryRefreshKey, setMemoryRefreshKey] = useState(0);
  // Phase 12: why the generated set used its difficulty (manual vs adaptive)
  const [adaptiveNotice, setAdaptiveNotice] = useState(null);

  async function loadHistory() {
    setHistoryLoading(true);
    setHistoryError("");
    try {
      const data = await getPracticeHistory(userId);
      setHistory(data.results || []);
    } catch (err) {
      setHistoryError(err.message || "Could not load your practice history.");
    } finally {
      setHistoryLoading(false);
    }
  }

  useEffect(() => {
    loadHistory();
  }, []);

  useEffect(() => {
    let cancelled = false;
    getSessionHistory(userId)
      .then((data) => {
        if (!cancelled) setLinkedSessions(data.sessions || []);
      })
      .catch(() => {
        if (!cancelled) setLinkedSessions([]);
      });
    return () => {
      cancelled = true;
    };
  }, [userId]);

  async function handleGenerate(e) {
    e.preventDefault();
    if (generating) return;
    if (!topic.trim()) {
      setError("Please choose a topic first.");
      return;
    }
    setError("");
    setGenerating(true);
    try {
      const data = await generatePractice(
        userId,
        topic.trim(),
        difficulty,
        questionType,
        Number(count),
        linkSessionId || null
      );
      setQuestions(data.questions || []);
      setResults([]);
      setIndex(0);
      setSelectedOption(null);
      setShortAnswer("");
      setLastResult(null);
      setAdaptiveNotice(
        data.difficulty
          ? { difficulty: data.difficulty, selection: data.difficulty_selection, reason: data.difficulty_reason }
          : null
      );
      setPhase("playing");
    } catch (err) {
      setError(
        err.message ||
          "Could not generate questions right now. Check that the backend is running and try again."
      );
    } finally {
      setGenerating(false);
    }
  }

  async function handleSubmit() {
    if (evaluating || lastResult) return;
    const current = questions[index];
    const answer = current.question_type === "mcq" ? selectedOption : shortAnswer.trim();
    if (!answer) {
      setError(
        current.question_type === "mcq"
          ? "Please select an option before submitting."
          : "Please type your answer before submitting."
      );
      return;
    }
    setError("");
    setEvaluating(true);
    try {
      const evaluation = await submitPracticeAnswer(userId, current.question_id, answer);
      setLastResult(evaluation);
      setResults((prev) => [...prev, evaluation]);
    } catch (err) {
      setError(
        err.message || "Could not evaluate this answer. Please try again."
      );
    } finally {
      setEvaluating(false);
    }
  }

  function handleNext() {
    setLastResult(null);
    setSelectedOption(null);
    setShortAnswer("");
    setError("");
    if (index + 1 >= questions.length) {
      setPhase("done");
      loadHistory();
      // Phase 12: new attempts may change adaptive recommendations.
      setMemoryRefreshKey((k) => k + 1);
    } else {
      setIndex(index + 1);
    }
  }

  function resetToSetup() {
    setPhase("setup");
    setQuestions([]);
    setResults([]);
    setIndex(0);
    setSelectedOption(null);
    setShortAnswer("");
    setLastResult(null);
    setAdaptiveNotice(null);
    setError("");
  }

  const current = questions[index] || null;
  const totalAwarded = results.reduce((sum, r) => sum + r.marks_awarded, 0);
  const totalMax = results.reduce((sum, r) => sum + r.max_marks, 0);
  const correctCount = results.filter((r) => r.is_correct).length;

  return (
    <main className="page">
      <div className="page-head">
        <h2>
          <Target size={24} aria-hidden /> Practice &amp; Assessment
        </h2>
        <p>
          Generate placement questions on a topic, answer them one by one, and get
          checked feedback with explanations. Every attempt is saved and counted —
          MCQs are marked exactly, short answers are judged by AI with marks
          calculated on the server.
        </p>
      </div>

      {error && (
        <div className="notice notice-error" role="alert" style={{ marginBottom: 16 }}>
          <p>{error}</p>
        </div>
      )}

      {/* ---------------------------------------------------------- setup phase */}
      {phase === "setup" && (
        <section className="card" aria-label="Practice setup">
          <h3>
            New practice set <span className="pill pill-green">Live — AI generated</span>
          </h3>
          <form onSubmit={handleGenerate}>
            <div className="form-grid">
              <label className="field">
                Topic
                <select
                  value={topic}
                  onChange={(e) => setTopic(e.target.value)}
                  disabled={generating}
                >
                  {TOPICS.map((t) => (
                    <option key={t} value={t}>
                      {t}
                    </option>
                  ))}
                </select>
              </label>
              <label className="field">
                Difficulty
                <select
                  value={difficulty}
                  onChange={(e) => setDifficulty(e.target.value)}
                  disabled={generating}
                >
                  <option value="easy">Easy</option>
                  <option value="medium">Medium</option>
                  <option value="hard">Hard</option>
                  <option value="adaptive">Adaptive (recommended for me)</option>
                </select>
                {difficulty === "adaptive" && (
                  <span style={{ fontSize: "0.8rem", color: "var(--muted)", fontWeight: 400 }}>
                    PrepMate picks the level from your recent practice scores and explains why.
                    With too little history it uses Medium and says so.
                  </span>
                )}
              </label>
              <label className="field">
                Question type
                <select
                  value={questionType}
                  onChange={(e) => setQuestionType(e.target.value)}
                  disabled={generating}
                >
                  <option value="mcq">Multiple choice (MCQ)</option>
                  <option value="short_answer">Short answer</option>
                </select>
              </label>
              <label className="field">
                Number of questions
                <select
                  value={count}
                  onChange={(e) => setCount(e.target.value)}
                  disabled={generating}
                >
                  <option value={1}>1</option>
                  <option value={3}>3</option>
                  <option value={5}>5</option>
                </select>
              </label>
              <label className="field">
                Link to a session (optional)
                <select
                  value={linkSessionId}
                  onChange={(e) => setLinkSessionId(e.target.value)}
                  disabled={generating || linkedSessions.length === 0}
                >
                  <option value="">Not linked to a session</option>
                  {linkedSessions.map((s) => (
                    <option key={s.session_id} value={s.session_id}>
                      Session {s.session_number} — {s.topics_covered?.join(", ") || "no topics yet"}
                    </option>
                  ))}
                </select>
              </label>
            </div>
            <button type="submit" className="btn" disabled={generating} style={{ marginTop: 16 }}>
              <Send size={16} /> {generating ? "Generating questions…" : "Generate questions"}
            </button>
            {generating && (
              <p style={{ color: "var(--muted)", marginTop: 10 }}>
                PrepMate is creating and saving your questions — this can take a few seconds.
              </p>
            )}
          </form>
        </section>
      )}

      {/* -------------------------------------------------------- playing phase */}
      {phase === "playing" && current && (
        <section className="card" aria-label="Practice question">
          {adaptiveNotice && (
            <div className="notice" role="status" style={{ marginBottom: 14 }}>
              <p>
                <strong>
                  {adaptiveNotice.selection === "adaptive" ? "Adaptive difficulty" : "Difficulty"}:{" "}
                  {DIFFICULTY_LABELS[adaptiveNotice.difficulty] || adaptiveNotice.difficulty}
                </strong>
                {adaptiveNotice.reason ? ` — ${adaptiveNotice.reason}` : ""}
              </p>
            </div>
          )}
          <p style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8 }}>
            <strong>
              Question {index + 1} of {questions.length}
            </strong>
            <span>
              <span className="pill pill-blue">{current.topic}</span>{" "}
              <span className="pill pill-grey">
                {DIFFICULTY_LABELS[current.difficulty] || current.difficulty}
              </span>{" "}
              <span className="pill pill-grey">{TYPE_LABELS[current.question_type] || current.question_type}</span>{" "}
              <span className="pill pill-amber">{fmtMarks(current.marks)} marks</span>
            </span>
          </p>
          <div className="practice-progress" aria-hidden>
            <div
              className="practice-progress-fill"
              style={{ width: `${((index + (lastResult ? 1 : 0)) / questions.length) * 100}%` }}
            />
          </div>

          <h3 style={{ marginTop: 14 }}>{current.question}</h3>

          {current.question_type === "mcq" ? (
            <div className="grid" style={{ gridTemplateColumns: "1fr", marginTop: 14 }}>
              {current.options.map((option) => (
                <button
                  key={option}
                  type="button"
                  className={`option-btn ${selectedOption === option ? "selected" : ""}`}
                  aria-pressed={selectedOption === option}
                  disabled={evaluating || Boolean(lastResult)}
                  onClick={() => setSelectedOption(option)}
                >
                  {option}
                </button>
              ))}
            </div>
          ) : (
            <div style={{ marginTop: 14 }}>
              <textarea
                className="practice-textarea"
                value={shortAnswer}
                onChange={(e) => setShortAnswer(e.target.value)}
                disabled={evaluating || Boolean(lastResult)}
                maxLength={2000}
                placeholder="Type your answer in your own words…"
                aria-label="Your short answer"
              />
              <p style={{ fontSize: "0.8rem", color: "var(--muted)", marginTop: 6 }}>
                {shortAnswer.length}/2000 characters
              </p>
            </div>
          )}

          {!lastResult && (
            <button
              type="button"
              className="btn"
              onClick={handleSubmit}
              disabled={evaluating}
              style={{ marginTop: 16 }}
            >
              <Send size={16} /> {evaluating ? "Evaluating…" : "Submit answer"}
            </button>
          )}

          {lastResult && (
            <>
              <div className={`eval-box ${lastResult.is_correct ? "correct" : "wrong"}`} role="status">
                <p style={{ display: "flex", alignItems: "center", gap: 8 }}>
                  {lastResult.is_correct ? (
                    <CheckCircle2 size={18} aria-hidden />
                  ) : (
                    <XCircle size={18} aria-hidden />
                  )}
                  <strong>
                    {lastResult.is_correct ? "Correct! " : "Not fully correct. "}
                    {fmtMarks(lastResult.marks_awarded)} / {fmtMarks(lastResult.max_marks)} marks
                  </strong>
                </p>
                <p>{lastResult.feedback}</p>
                <p>
                  <strong>Correct answer:</strong> {lastResult.correct_answer}
                </p>
                <p>
                  <strong>Why:</strong> {lastResult.explanation}
                </p>
                {lastResult.key_concepts_covered?.length > 0 && (
                  <p>
                    <strong>You covered:</strong> {lastResult.key_concepts_covered.join(", ")}
                  </p>
                )}
                {lastResult.missing_points?.length > 0 && (
                  <p>
                    <strong>Still to add:</strong> {lastResult.missing_points.join(", ")}
                  </p>
                )}
              </div>
              <button type="button" className="btn" onClick={handleNext} style={{ marginTop: 16 }}>
                {index + 1 >= questions.length ? "See final score" : "Next question"}{" "}
                <ChevronRight size={16} />
              </button>
            </>
          )}
        </section>
      )}

      {/* ----------------------------------------------------------- done phase */}
      {phase === "done" && (
        <section className="card" aria-label="Practice result summary">
          <h3>
            Practice complete{" "}
            <span className={`pill ${correctCount === results.length ? "pill-green" : "pill-amber"}`}>
              {correctCount} of {results.length} correct
            </span>
          </h3>
          <p style={{ fontSize: "1.05rem", marginTop: 10 }}>
            <strong>
              Final score: {fmtMarks(totalAwarded)} / {fmtMarks(totalMax)} marks
            </strong>
          </p>
          <p style={{ color: "var(--muted)" }}>
            Every attempt above is saved in your history below. Review the explanations,
            then generate a fresh set when ready.
          </p>
          <button type="button" className="btn" onClick={resetToSetup} style={{ marginTop: 12 }}>
            <RotateCcw size={16} /> Practice again
          </button>
        </section>
      )}

      <div style={{ height: 16 }} />

      {/* -------------------------------------------------------------- history */}
      <section className="card" aria-label="Practice history">
        <h3>
          <History size={18} aria-hidden /> Your assessment history{" "}
          <span className="pill pill-grey">{history.length} attempts shown</span>
        </h3>
        {historyLoading ? (
          <p style={{ color: "var(--muted)" }}>Loading your saved attempts…</p>
        ) : historyError ? (
          <div className="notice notice-error" role="alert">
            <p>{historyError}</p>
          </div>
        ) : history.length === 0 ? (
          <p style={{ color: "var(--muted)" }}>
            No practice attempts yet. Generate your first set above — results will appear here.
          </p>
        ) : (
          history.map((item, i) => (
            <div className="history-item" key={`${item.question_id}-${i}`}>
              <p style={{ display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" }}>
                <span className="pill pill-blue">{item.topic}</span>
                <span className="pill pill-grey">
                  {DIFFICULTY_LABELS[item.difficulty] || item.difficulty}
                </span>
                <span className="pill pill-grey">
                  {TYPE_LABELS[item.question_type] || item.question_type}
                </span>
                <span className={`pill ${item.is_correct ? "pill-green" : "pill-amber"}`}>
                  {fmtMarks(item.marks_awarded)}/{fmtMarks(item.max_marks)} marks
                </span>
              </p>
              <p style={{ marginTop: 6 }}>{item.feedback}</p>
              <p style={{ color: "var(--muted)", fontSize: "0.85rem" }}>
                Your answer: {item.submitted_answer}
              </p>
            </div>
          ))
        )}
      </section>

      <div style={{ height: 16 }} />

      {/* Phase 11: rate practice difficulty/evaluation; builds memory */}
      <FeedbackForm
        title="Rate your practice experience"
        categories={[
          { value: "practice_difficulty", label: "Practice difficulty" },
          { value: "practice_evaluation", label: "Practice evaluation" },
          { value: "overall_experience", label: "Overall experience" },
        ]}
        initialTopic={topic}
        onSubmitted={() => setMemoryRefreshKey((k) => k + 1)}
      />

      <div style={{ height: 16 }} />

      <MemoryAndFeedback refreshKey={memoryRefreshKey} />

      <div style={{ height: 16 }} />

      {/* Phase 12: recommendations from real attempts + feedback */}
      <AdaptiveLearning refreshKey={memoryRefreshKey} />
    </main>
  );
}
