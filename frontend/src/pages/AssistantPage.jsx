import { Bot, Send } from "lucide-react";
import BackendNotice from "../components/BackendNotice.jsx";

// Learning assistant SHELL (Phase 2). The input is disabled and no sample
// AI replies are shown, because faking AI answers would be misleading.
// Gemini + LangGraph teaching arrives in Phases 6, 7 and 9.
const sampleTopics = ["Java loops", "SQL JOINs", "Python functions", "DSA arrays", "Aptitude percentages"];

export default function AssistantPage() {
  return (
    <main className="page">
      <div className="page-head">
        <h2>
          <Bot size={24} aria-hidden /> Learning Assistant
        </h2>
        <p>
          This is the layout for asking questions and learning concepts. The AI
          teaching itself connects in Phase 9 — until then, nothing is sent
          anywhere.
        </p>
      </div>

      <BackendNotice phaseText="Gemini (Phase 6) and the LangGraph workflow (Phase 7) will power this chat in Phase 9." />

      <div style={{ height: 16 }} />
      <section className="card" aria-label="Assistant chat preview">
        <h3>
          Ask PrepMate <span className="pill pill-grey">Chat not connected yet</span>
        </h3>

        <div className="chip-row" aria-label="Example topics (disabled in Phase 2)">
          {sampleTopics.map((t) => (
            <button key={t} type="button" className="chip" disabled>
              {t}
            </button>
          ))}
        </div>

        <div className="chat-box">
          <div className="notice">
            <Bot size={19} />
            <p>
              In Phase 9 this empty space will show the conversation. Sample AI
              replies are deliberately not drawn here, so the design never
              pretends the AI has answered.
            </p>
          </div>
        </div>

        <form
          className="chat-input-row"
          onSubmit={(e) => e.preventDefault()}
          aria-label="Assistant input (disabled in Phase 2)"
        >
          <input
            type="text"
            placeholder="Type your question here once Phase 9 is live…"
            disabled
            aria-disabled="true"
          />
          <button type="submit" className="btn" disabled>
            <Send size={16} /> Send
          </button>
        </form>
      </section>
    </main>
  );
}
