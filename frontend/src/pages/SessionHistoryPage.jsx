import { History } from "lucide-react";
import BackendNotice from "../components/BackendNotice.jsx";
import { sampleSessions } from "../data/sampleData.js";

// Session history preview (sample rows). Real history — including the
// Session 1 vs Session 5 comparison — is built in Phase 13 from MongoDB.
export default function SessionHistoryPage() {
  return (
    <main className="page">
      <div className="page-head">
        <h2>
          <History size={24} aria-hidden /> Session History
        </h2>
        <p>
          Sample rows show the table layout. Real session records, stored
          preferences and scores arrive in Phase 13.
        </p>
      </div>

      <BackendNotice phaseText="Real session history and the Session 1 vs Session 5 comparison page arrive in Phase 13." />

      <div style={{ height: 16 }} />
      <section className="card" aria-label="Sample session history table">
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Session</th>
                <th>Date</th>
                <th>Topic</th>
                <th>Summary</th>
                <th>Practice score</th>
              </tr>
            </thead>
            <tbody>
              {sampleSessions.map((s) => (
                <tr key={s.number}>
                  <td>
                    <span className="pill pill-blue">Session {s.number}</span>
                  </td>
                  <td>{s.date}</td>
                  <td>{s.topic}</td>
                  <td>{s.summary}</td>
                  <td>{s.score}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p>Dates and scores show “sample / –” because no sessions have been recorded yet.</p>
      </section>
    </main>
  );
}
