import { Link } from "react-router-dom";
import { ArrowRight, Lock } from "lucide-react";
import BackendNotice from "../components/BackendNotice.jsx";
import ProgressBar from "../components/ProgressBar.jsx";
import { sampleWeekPlan } from "../data/sampleData.js";

// Learning plan preview. The "Approve plan" action is intentionally disabled:
// real plan generation + user approval arrive in Phase 8.
export default function LearningPlanPage() {
  return (
    <main className="page">
      <div className="page-head">
        <h2>Your Learning Plan</h2>
        <p>
          A sample week plan covering Java, Python, SQL, DSA and aptitude.
          Real plans will be generated from your onboarding answers in Phase 8.
        </p>
      </div>

      <BackendNotice phaseText="Plan generation and saving to MongoDB arrive in Phase 8." />

      <div style={{ height: 16 }} />
      <section className="card">
        <h3>
          This week's plan <span className="pill pill-grey">Sample</span>
        </h3>
        {sampleWeekPlan.map((d) => (
          <ProgressBar key={d.day} label={`${d.day} — ${d.topic}`} value={d.progress} tone={d.tone} />
        ))}
        <div style={{ display: "flex", gap: 10, flexWrap: "wrap", marginTop: 14 }}>
          <button type="button" className="btn" disabled title="Plan approval arrives in Phase 8">
            <Lock size={16} /> Approve Plan (Phase 8)
          </button>
          <Link to="/assistant" className="btn btn-secondary">
            Start learning <ArrowRight size={16} />
          </Link>
        </div>
        <p>Approval is disabled now on purpose: Phase 8 adds user approval before a real plan is saved.</p>
      </section>
    </main>
  );
}
