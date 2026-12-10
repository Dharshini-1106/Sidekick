import { Link } from "react-router-dom";
import {
  ArrowRight,
  Bot,
  Brain,
  GraduationCap,
  Map,
  Target,
  TrendingUp,
} from "lucide-react";
import BackendNotice from "../components/BackendNotice.jsx";

// Landing page (route "/"). It lives OUTSIDE the sidebar layout and its
// buttons open the Phase 2 UI preview (dashboard), not a working AI.
const features = [
  {
    icon: Map,
    title: "Personalized learning plan",
    text: "A week-by-week placement plan for Java, Python, SQL, DSA and aptitude, matched to your goal and timeline.",
  },
  {
    icon: Bot,
    title: "AI learning assistant",
    text: "Concept teaching with simple examples and step-by-step explanations, adapted to how you learn best.",
  },
  {
    icon: Target,
    title: "Practice with evaluation",
    text: "Practice questions with clear, verified feedback so you can see exactly where marks are lost.",
  },
  {
    icon: Brain,
    title: "Memory that adapts",
    text: "PrepMate remembers your preferences, strengths and weak areas — and changes its teaching in later sessions.",
  },
  {
    icon: TrendingUp,
    title: "Progress you can compare",
    text: "Session history and score trends show real improvement over time, backed by stored records.",
  },
];

export default function LandingPage() {
  return (
    <>
      <header className="landing-nav">
        <Link to="/" className="brand">
          <span className="brand-mark">
            <GraduationCap size={24} />
          </span>
          <span>
            <span className="brand-name">PrepMate AI</span>
            <br />
            <span className="brand-sub">Personal Placement Preparation Sidekick</span>
          </span>
        </Link>
        <span className="spacer" style={{ flex: 1 }} />
        <nav>
          <Link to="/dashboard">Dashboard</Link>
          <Link to="/learning-plan">Learning Plan</Link>
          <Link to="/progress">Progress</Link>
        </nav>
        <Link to="/dashboard" className="btn">
          Open UI Preview <ArrowRight size={17} />
        </Link>
      </header>

      <main>
        <section className="hero">
          <span className="pill pill-blue">Placement preparation, made personal</span>
          <h1>
            Your placement sidekick that <span>remembers how you learn</span>
          </h1>
          <p>
            PrepMate AI builds your learning plan, teaches programming, SQL, DSA
            and aptitude, practices with you — and adapts its explanations from
            your feedback and past sessions.
          </p>
          <div className="hero-actions">
            <Link to="/dashboard" className="btn">
              View the Phase 2 UI Preview <ArrowRight size={17} />
            </Link>
            <Link to="/assistant" className="btn btn-secondary">
              See the Assistant Layout
            </Link>
          </div>
          <p style={{ marginTop: 18 }}>
            <BackendNotice phaseText="The assistant, plans and practice connect to the backend in Phases 5–10." />
          </p>
        </section>

        <section className="section">
          <h2>What PrepMate AI will do</h2>
          <p className="section-sub">
            Every feature below is being built phase by phase. This page is the
            Phase 2 design preview — nothing here calls an AI model yet.
          </p>
          <div className="grid grid-2" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))" }}>
            {features.map(({ icon: Icon, title, text }) => (
              <div className="card" key={title}>
                <span className="feature-icon">
                  <Icon size={22} />
                </span>
                <h3>{title}</h3>
                <p>{text}</p>
              </div>
            ))}
          </div>
        </section>

        <section className="section">
          <h2>How it will work</h2>
          <p className="section-sub">Three simple steps, repeated every study session:</p>
          <div className="grid grid-2" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))" }}>
            <div className="card">
              <h3>1. Tell PrepMate your goal</h3>
              <p>Onboarding collects your target role, current level and daily study time.</p>
            </div>
            <div className="card">
              <h3>2. Learn and practice</h3>
              <p>Follow your plan, ask questions, and attempt practice sets with feedback.</p>
            </div>
            <div className="card">
              <h3>3. It adapts next time</h3>
              <p>Feedback and scores are stored, so later sessions teach in your preferred style.</p>
            </div>
          </div>
        </section>
      </main>
    </>
  );
}
