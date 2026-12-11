import { useEffect, useRef, useState } from "react";
import { Bot, RotateCcw, Send, User } from "lucide-react";
import { useAuth } from "../context/AuthContext.jsx";
import { sendAssistantMessage } from "../services/api.js";
import FeedbackForm from "../components/FeedbackForm.jsx";
import MemoryAndFeedback from "../components/MemoryAndFeedback.jsx";
import AdaptiveLearning from "../components/AdaptiveLearning.jsx";

// Learning assistant (Phase 9): real chat with the backend.
// The backend loads this student's saved profile + latest learning plan,
// detects intent/topic, answers with the AI provider in their preferred style,
// and saves the turn under a session id. Nothing here is faked:
// errors are shown honestly and no sample AI replies are rendered.

const suggestionTopics = [
  "Java loops",
  "SQL JOINs",
  "Python functions",
  "DSA arrays",
  "Aptitude percentages",
];

function newSessionId() {
  if (typeof crypto !== "undefined" && crypto.randomUUID) {
    return crypto.randomUUID();
  }
  return `session-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

const INTENT_LABELS = {
  learning_plan: "Learning plan",
  learn_concept: "Learn concept",
  practice: "Practice",
  interview_prep: "Interview prep",
  general_placement: "Placement guidance",
};

export default function AssistantPage() {
  const { userId, user } = useAuth();
  const [messages, setMessages] = useState([
    {
      role: "assistant",
      content:
        "Hi! I'm PrepMate, your placement-preparation tutor. Ask me to explain a concept, " +
        "and I'll answer using your saved profile and learning plan — in the explanation " +
        "style you chose at onboarding. Try a topic chip below or type your own question.",
      meta: null,
    },
  ]);
  const [input, setInput] = useState("");
  const [sessionId, setSessionId] = useState(() => newSessionId());
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  // Phase 11: last detected topic (prefills feedback) + memory reload trigger
  const [lastTopic, setLastTopic] = useState("");
  const [memoryRefreshKey, setMemoryRefreshKey] = useState(0);
  const bottomRef = useRef(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, sending]);

  async function ask(question) {
    const text = question.trim();
    if (!text || sending) return;
    setError("");
    setMessages((prev) => [...prev, { role: "user", content: text, meta: null }]);
    setInput("");
    setSending(true);
    try {
      const reply = await sendAssistantMessage(userId, text, sessionId);
      // The backend resolves/generates the session id; keep using it.
      if (reply.session_id) setSessionId(reply.session_id);
      if (reply.detected_topic) setLastTopic(reply.detected_topic);
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: reply.response,
          meta: {
            intent: reply.detected_intent,
            topic: reply.detected_topic,
            style: reply.explanation_style_used,
            planTopic: reply.relevant_learning_plan_topic,
            nextAction: reply.next_suggested_action,
          },
        },
      ]);
    } catch (err) {
      setError(
        err.message ||
          "The assistant could not reply right now. Check that the backend is running and try again."
      );
    } finally {
      setSending(false);
    }
  }

  function startNewConversation() {
    setSessionId(newSessionId());
    setError("");
    setInput("");
    setMessages([
      {
        role: "assistant",
        content:
          "New conversation started. Your previous chats stay saved under their own " +
          "session — ask me anything about your preparation.",
        meta: null,
      },
    ]);
  }

  return (
    <main className="page">
      <div className="page-head">
        <h2>
          <Bot size={24} aria-hidden /> Learning Assistant
        </h2>
        <p>
          Ask PrepMate to teach concepts for your placement preparation. Answers adapt
          to your saved profile (goals, difficult topics, explanation style) and your
          latest learning plan, and every turn is saved to this session in MongoDB.
        </p>
      </div>

      <section className="card" aria-label="Assistant chat">
        <h3>
          Ask PrepMate{" "}
          <span className="pill pill-green">Live — AI via backend</span>
          <button
            type="button"
            className="btn btn-secondary"
            style={{ float: "right" }}
            onClick={startNewConversation}
            disabled={sending}
          >
            <RotateCcw size={15} /> New conversation
          </button>
        </h3>

        <div className="chip-row" aria-label="Suggested topics">
          {suggestionTopics.map((t) => (
            <button
              key={t}
              type="button"
              className="chip"
              disabled={sending}
              onClick={() => ask(`Explain ${t} simply with an example.`)}
            >
              {t}
            </button>
          ))}
        </div>

        <div className="chat-box" aria-live="polite">
          {messages.map((msg, index) => (
            <div
              key={index}
              className={`chat-bubble ${
                msg.role === "user" ? "bubble-user" : "bubble-assistant"
              }`}
            >
              <div style={{ display: "flex", gap: 6, alignItems: "center", marginBottom: 4, opacity: 0.85 }}>
                {msg.role === "user" ? <User size={14} /> : <Bot size={14} />}
                <strong style={{ fontSize: "0.78rem" }}>
                  {msg.role === "user" ? "You" : "PrepMate"}
                </strong>
              </div>
              {msg.content}
              {msg.meta && (
                <>
                  <div className="chat-meta">
                    {msg.meta.intent && (
                      <span className="pill pill-blue">
                        {INTENT_LABELS[msg.meta.intent] || msg.meta.intent}
                      </span>
                    )}
                    {msg.meta.topic && (
                      <span className="pill pill-grey">Topic: {msg.meta.topic}</span>
                    )}
                    {msg.meta.style && (
                      <span className="pill pill-grey">Style: {msg.meta.style}</span>
                    )}
                    {msg.meta.planTopic && (
                      <span className="pill pill-green">In your plan: {msg.meta.planTopic}</span>
                    )}
                  </div>
                  {msg.meta.nextAction && (
                    <div className="chat-next-action">Next: {msg.meta.nextAction}</div>
                  )}
                </>
              )}
            </div>
          ))}
          {sending && (
            <div className="chat-bubble bubble-assistant bubble-loading">
              PrepMate is thinking — loading your profile, plan and this session's
              earlier messages…
            </div>
          )}
          <div ref={bottomRef} />
        </div>

        {error && (
          <div className="notice notice-error" role="alert" style={{ marginBottom: 12 }}>
            <p>{error}</p>
          </div>
        )}

        <form
          className="chat-input-row"
          onSubmit={(e) => {
            e.preventDefault();
            ask(input);
          }}
          aria-label="Assistant input"
        >
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask, e.g. “Explain SQL JOINs with a small example”"
            disabled={sending}
            maxLength={2000}
            aria-label="Your question"
          />
          <button type="submit" className="btn" disabled={sending || !input.trim()}>
            <Send size={16} /> {sending ? "Sending…" : "Send"}
          </button>
        </form>
        <p style={{ fontSize: "0.8rem", color: "var(--muted)", marginTop: 10 }}>
          Logged in as <strong>{user?.name}</strong> ({user?.email}) · session{" "}
          <code>{sessionId.slice(0, 8)}…</code> · “New conversation” starts a fresh
          session without deleting saved history.
        </p>
        <p style={{ fontSize: "0.8rem", color: "var(--muted)", marginTop: 4 }}>
          Live replies depend on the AI provider being reachable right now — a
          configured API key alone does not guarantee connectivity. If generation
          fails, you’ll see an honest error here and nothing is saved.
        </p>
      </section>

      <div style={{ height: 16 }} />

      {/* Phase 11: rate explanations; feedback builds confirmed preferences */}
      <FeedbackForm
        title="Rate this explanation"
        categories={[{ value: "explanation", label: "Explanation" }]}
        fixedCategory="explanation"
        initialTopic={lastTopic}
        sessionId={sessionId}
        onSubmitted={() => setMemoryRefreshKey((k) => k + 1)}
      />

      <div style={{ height: 16 }} />

      <MemoryAndFeedback refreshKey={memoryRefreshKey} />

      <div style={{ height: 16 }} />

      {/* Phase 12: what PrepMate adapted from your feedback + attempts */}
      <AdaptiveLearning refreshKey={memoryRefreshKey} />
    </main>
  );
}
