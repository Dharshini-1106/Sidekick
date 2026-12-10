import { useState } from "react";
import { Lock, Target } from "lucide-react";
import BackendNotice from "../components/BackendNotice.jsx";
import { samplePracticeQuestion } from "../data/sampleData.js";

// Practice preview. Selecting an option only highlights it locally in the
// browser — nothing is scored, saved, or sent to a server in Phase 2.
// Real question generation + verified evaluation arrive in Phase 10.
export default function PracticePage() {
  const [selected, setSelected] = useState(null);

  return (
    <main className="page">
      <div className="page-head">
        <h2>
          <Target size={24} aria-hidden /> Practice &amp; Assessment
        </h2>
        <p>
          One static sample question shows the layout. Your selection below is
          UI-only: it is not checked and not saved.
        </p>
      </div>

      <BackendNotice phaseText="AI question generation and verified scoring arrive in Phase 10." />

      <div style={{ height: 16 }} />
      <section className="card" aria-label="Sample practice question">
        <p>
          <span className="pill pill-blue">{samplePracticeQuestion.topic}</span>{" "}
          <span className="pill pill-grey">{samplePracticeQuestion.difficulty}</span>
        </p>
        <h3 style={{ marginTop: 12 }}>{samplePracticeQuestion.question}</h3>

        <div className="grid" style={{ gridTemplateColumns: "1fr", marginTop: 14 }}>
          {samplePracticeQuestion.options.map((option) => (
            <button
              key={option}
              type="button"
              className={`option-btn ${selected === option ? "selected" : ""}`}
              onClick={() => setSelected(option)}
              aria-pressed={selected === option}
            >
              {option}
            </button>
          ))}
        </div>

        <p style={{ marginTop: 14 }}>
          {selected
            ? `You selected "${selected}" for layout preview only — this is not marked correct or wrong.`
            : "Select an option to preview the interaction. No answer is submitted in Phase 2."}
        </p>
        <button type="button" className="btn" disabled title="Answer evaluation arrives in Phase 10">
          <Lock size={16} /> Submit Answer (Phase 10)
        </button>
      </section>
    </main>
  );
}
