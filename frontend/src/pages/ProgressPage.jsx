import { TrendingUp } from "lucide-react";
import BackendNotice from "../components/BackendNotice.jsx";
import ProgressBar from "../components/ProgressBar.jsx";
import StatCard from "../components/StatCard.jsx";
import { sampleStats, sampleSubjects, sampleWeakAreas } from "../data/sampleData.js";
import { Award } from "lucide-react";

// Progress preview with sample subject bars. Real progress is calculated
// from stored assessment results in Phases 10 and 13.
export default function ProgressPage() {
  const practiceStat = sampleStats[1];

  return (
    <main className="page">
      <div className="page-head">
        <h2>
          <TrendingUp size={24} aria-hidden /> Your Progress
        </h2>
        <p>
          Sample subject progress for layout testing. Verified scores and real
          trends will appear here once practice results are stored (Phase 10+).
        </p>
      </div>

      <BackendNotice phaseText="Real progress data arrives in Phase 13 from MongoDB session and score records." />

      <div style={{ height: 16 }} />
      <div className="grid grid-stats">
        <StatCard icon={Award} value={practiceStat.value} label={practiceStat.label} note={practiceStat.note} />
        <StatCard icon={TrendingUp} value="38%" label="Overall plan progress" note="Sample figure" />
      </div>

      <div className="grid grid-2">
        <section className="card" aria-label="Subject progress (sample)">
          <h3>
            Subject progress <span className="pill pill-grey">Sample</span>
          </h3>
          {sampleSubjects.map((s) => (
            <ProgressBar key={s.name} label={s.name} value={s.progress} />
          ))}
        </section>

        <section className="card" aria-label="Focus areas (sample)">
          <h3>Focus areas</h3>
          <p>Sample weak areas the weekly plan should revisit:</p>
          <ul className="list">
            {sampleWeakAreas.map((topic) => (
              <li key={topic}>
                <span className="pill pill-amber">{topic}</span>
              </li>
            ))}
          </ul>
        </section>
      </div>
    </main>
  );
}
