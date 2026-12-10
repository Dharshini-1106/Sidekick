import { Link } from "react-router-dom";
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

// Dashboard: a summary of today. All numbers are SAMPLE until Phase 5+ APIs.
const statIcons = [BookOpen, Target, Flame, Award];

export default function DashboardPage() {
  const student = useStudent();

  return (
    <main className="page">
      <div className="page-head">
        <h2>Welcome, {student.name}</h2>
        <p>
          Goal: {student.goal}. Here is your study overview — every figure on
          this page is sample data used only for the Phase 2 layout.
        </p>
      </div>

      <BackendNotice phaseText="Real profile and progress data arrives with onboarding and progress APIs in Phases 5 and 13." />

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
