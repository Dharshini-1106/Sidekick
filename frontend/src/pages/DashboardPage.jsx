import { useEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import {
  ArrowRight,
  Award,
  BookOpen,
  CheckCircle2,
  Map,
  Target,
} from "lucide-react";
import StatCard from "../components/StatCard.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import {
  getAdaptiveRecommendations,
  getLearningPlan,
  getPracticeHistory,
  getProfile,
} from "../services/api.js";

// Dashboard (final corrections): every figure is calculated from the
// logged-in student's REAL MongoDB records — profile, saved plan,
// practice attempts (backend-computed marks) and adaptive weak topics.
// No sample statistics anywhere; missing data shows an honest empty
// state with the next step instead of invented numbers.
function averagePercent(results) {
  const scored = (results || []).filter((r) => r.max_marks > 0);
  if (scored.length === 0) return null;
  const awarded = scored.reduce((sum, r) => sum + (r.marks_awarded || 0), 0);
  const possible = scored.reduce((sum, r) => sum + r.max_marks, 0);
  return possible > 0 ? Math.round((awarded / possible) * 100) : null;
}

export default function DashboardPage() {
  const { user, userId } = useAuth();
  const location = useLocation();
  const savedState = location.state?.profileSaved; // "created" | "updated" | undefined
  const [loading, setLoading] = useState(true);
  const [profile, setProfile] = useState(null);
  const [plan, setPlan] = useState(null);
  const [attempts, setAttempts] = useState(0);
  const [avgScore, setAvgScore] = useState(null);
  const [weakTopics, setWeakTopics] = useState([]);
  const [loadError, setLoadError] = useState("");

  useEffect(() => {
    if (!userId) return undefined;
    let cancelled = false;
    (async () => {
      setLoading(true);
      setLoadError("");
      const [profileRes, planRes, historyRes, adaptiveRes] = await Promise.allSettled([
        getProfile(userId),
        getLearningPlan(userId),
        getPracticeHistory(userId),
        getAdaptiveRecommendations(userId),
      ]);
      if (cancelled) return;
      if (profileRes.status === "fulfilled") setProfile(profileRes.value);
      if (planRes.status === "fulfilled") setPlan(planRes.value);
      if (historyRes.status === "fulfilled") {
        const results = historyRes.value.results || [];
        setAttempts(historyRes.value.total_attempts ?? results.length);
        setAvgScore(averagePercent(results));
      } else {
        setLoadError("Some of your dashboard data could not be loaded. Please refresh the page.");
      }
      if (adaptiveRes.status === "fulfilled") {
        setWeakTopics(adaptiveRes.value.weak_topics || []);
      }
      setLoading(false);
    })();
    return () => {
      cancelled = true;
    };
  }, [userId]);

  const firstPhase = plan?.phases?.[0] || null;
  const profileWeakTopics = profile?.difficult_topics || [];

  return (
    <main className="page">
      <div className="page-head">
        <h2>Welcome, {user?.name || "there"}</h2>
        <p>
          {profile
            ? `Goal: ${profile.target_role}. Everything below is calculated from your saved records.`
            : "Complete onboarding once, and PrepMate will personalise your plan, teaching and practice around your goal."}
        </p>
      </div>

      {savedState && (
        <div className="notice notice-success" role="status" style={{ marginBottom: 16 }}>
          <CheckCircle2 size={19} />
          <p>
            <strong>
              Profile {savedState === "updated" ? "updated" : "saved"} successfully in MongoDB.
            </strong>{" "}
            You can reopen Onboarding any time to edit it — the figures below update from your
            real profile, plan and practice records.
          </p>
        </div>
      )}

      {loadError && (
        <div className="notice notice-error" role="alert" style={{ marginBottom: 16 }}>
          <p>{loadError}</p>
        </div>
      )}

      {!loading && !profile && (
        <div className="notice" role="status" style={{ marginBottom: 16 }}>
          <p>
            <strong>No onboarding profile yet.</strong> Your plan, assistant teaching and practice
            adapt from your profile —{" "}
            <Link to="/onboarding">complete onboarding</Link> to get started.
          </p>
        </div>
      )}

      <div className="grid grid-stats">
        <StatCard
          icon={BookOpen}
          value={loading ? "…" : profile ? "Completed" : "Not completed"}
          label="Onboarding profile"
          note={profile ? "Saved in MongoDB" : "Complete onboarding to personalise PrepMate"}
        />
        <StatCard
          icon={Map}
          value={loading ? "…" : plan ? `${plan.duration_weeks} weeks` : "Not generated"}
          label="Learning plan"
          note={plan ? `${plan.phases?.length || 0} phase(s) saved` : "Generate one on the Learning Plan page"}
        />
        <StatCard
          icon={Target}
          value={loading ? "…" : attempts}
          label="Practice attempts"
          note={attempts > 0 ? "From your real submissions" : "No attempts yet — try Practice"}
        />
        <StatCard
          icon={Award}
          value={loading ? "…" : avgScore != null ? `${avgScore}%` : "No attempts"}
          label="Average practice score"
          note={avgScore != null ? "Backend-verified marks" : "Appears after your first evaluated answer"}
        />
      </div>

      <div style={{ height: 16 }} />
      <div className="grid grid-2">
        <section className="card" aria-label="Current focus">
          <h3>Your current focus</h3>
          {loading ? (
            <p style={{ color: "var(--muted)", marginTop: 8 }}>Loading your saved plan…</p>
          ) : firstPhase ? (
            <>
              <p style={{ marginTop: 8 }}>
                <strong>
                  Phase {firstPhase.phase_number}: {firstPhase.name}
                </strong>{" "}
                <span style={{ color: "var(--muted)" }}>({firstPhase.weeks})</span>
              </p>
              <p style={{ color: "var(--muted)", marginTop: 4 }}>{firstPhase.objective}</p>
              <p style={{ marginTop: 10 }}>
                {firstPhase.topics.map((topic) => (
                  <span key={topic} className="pill pill-blue" style={{ marginRight: 6 }}>
                    {topic}
                  </span>
                ))}
              </p>
              <Link to="/learning-plan" className="btn btn-secondary" style={{ marginTop: 12 }}>
                View full plan <ArrowRight size={16} />
              </Link>
            </>
          ) : (
            <>
              <p style={{ color: "var(--muted)", marginTop: 8 }}>
                No learning plan yet. PrepMate generates a personalised plan from your onboarding
                profile — when the AI provider is reachable, your plan appears here.
              </p>
              <Link to="/learning-plan" className="btn btn-secondary" style={{ marginTop: 12 }}>
                Go to Learning Plan <ArrowRight size={16} />
              </Link>
            </>
          )}
        </section>

        <section className="card" aria-label="Weak areas">
          <h3>Weak areas to improve</h3>
          {loading ? (
            <p style={{ color: "var(--muted)", marginTop: 8 }}>Calculating from your attempts…</p>
          ) : weakTopics.length > 0 ? (
            <>
              <p style={{ color: "var(--muted)", marginTop: 6 }}>
                Calculated from your practice attempts and feedback (Adaptive Learning):
              </p>
              <p style={{ marginTop: 10 }}>
                {weakTopics.map((topic) => (
                  <span key={topic} className="pill pill-amber" style={{ marginRight: 6 }}>
                    {topic}
                  </span>
                ))}
              </p>
            </>
          ) : profileWeakTopics.length > 0 ? (
            <>
              <p style={{ color: "var(--muted)", marginTop: 6 }}>
                From your onboarding profile — practise and share feedback and PrepMate will
                calculate evidence-based weak topics here:
              </p>
              <p style={{ marginTop: 10 }}>
                {profileWeakTopics.map((topic) => (
                  <span key={topic} className="pill pill-amber" style={{ marginRight: 6 }}>
                    {topic}
                  </span>
                ))}
              </p>
            </>
          ) : (
            <p style={{ color: "var(--muted)", marginTop: 8 }}>
              No weak areas recorded yet. After you practise and submit feedback, PrepMate
              calculates them from your real attempts — nothing is guessed here.
            </p>
          )}
          <Link to="/practice" className="btn" style={{ marginTop: 12 }}>
            <Target size={16} /> Go to Practice
          </Link>
        </section>
      </div>
    </main>
  );
}
