import { Link, useLocation } from "react-router-dom";
import {
  ArrowRight,
  Award,
  BookOpen,
  CheckCircle2,
  Clock,
  Flame,
  Target,
} from "lucide-react";
import BackendNotice from "../components/BackendNotice.jsx";
import ProgressBar from "../components/ProgressBar.jsx";
import StatCard from "../components/StatCard.jsx";
import { useStudent } from "../context/StudentContext.jsx";
import {
  sampleStats,
  sampleTodayPlan,
  sampleWeakAreas,
} from "../data/sampleData.js";

// Dashboard: study summary (sample figures) plus the real Phase 5
// profile saved state passed from the onboarding form.
const statIcons = [BookOpen, Target, Flame, Award];

export default function DashboardPage() {
  const student = useStudent();
  const location = useLocation();
  const savedState = location.state?.profileSaved; // "created" | "updated" | undefined

  return (
    <main className="page">
      <div className="page-head">
        <h2>Welcome, {student.name}</h2>
        <p>
          Goal: {student.goal}. Here is your study overview — every figure on
          this page is sample data used only for the Phase 2 layout.
        </p>
      </div>

      {savedState && (
        <div className="notice notice-success" role="status" style={{ marginBottom: 16 }}>
          <CheckCircle2 size={19} />
          <p>
            <strong>
              Profile {savedState === "updated" ? "updated" : "saved"} successfully in MongoDB.
            </strong>{" "}
            You can reopen Onboarding any time to edit it. The cards below are
            still sample layout data — real progress arrives in later phases.
          </p>
        </div>
      )}

      <BackendNotice phaseText="Your onboarding profile is now saved for real via the Phase 5 API. Real progress data arrives with later phases." />

      <div style={{ height: 16, display: "flex", gap: 10, flexWrap: "wrap" }}>
        <Link to="/onboarding" className="btn btn-secondary">
          {savedState ? "Edit your profile" : "Complete onboarding / Edit profile"} <ArrowRight size={16} />
        </Link>
      </div>
      <div style={{ height: 16 }} />
      <div className="grid grid-stats">
        {sampleStats.map((s, i) => (
          <StatCard key={s.label} icon={statIcons[i]} value={s.value} label={s.label} note={s.note} />
        ))}
      </div>

      <div className="grid grid-2">
        <section className="card" aria-label="Today's plan (sample)">
          <h3>
            <Clock size={18} aria-hidden /> Today's plan <span className="pill pill-grey">Sample</span>
          </h3>
          <ul className="list">
            {sampleTodayPlan.map((item) => (
              <li key={item.topic}>
                <CheckCircle2 size={18} aria-hidden />
                <span style={{ flex: 1 }}>{item.topic}</span>
                <span className={`pill ${item.status}`}>{item.statusText}</span>
              </li>
            ))}
          </ul>
          <div style={{ marginTop: 16 }}>
            <Link to="/learning-plan" className="btn btn-secondary">
              View full plan <ArrowRight size={16} />
            </Link>
          </div>
        </section>

        <section className="card" aria-label="Weak areas (sample)">
          <h3>Weak areas to improve</h3>
          <p>Sample list — real weak areas will be calculated from practice results in Phase 10.</p>
          {sampleWeakAreas.map((topic) => (
            <ProgressBar key={topic} label={topic} value={35} tone="amber" />
          ))}
          <Link to="/practice" className="btn" style={{ marginTop: 8 }}>
            <Target size={16} /> Go to Practice
          </Link>
        </section>
      </div>
    </main>
  );
}
