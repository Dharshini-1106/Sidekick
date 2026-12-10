import { Info } from "lucide-react";

// Honest "not connected yet" banner. Every Phase 2 page that will later
// talk to the backend uses this, so nobody mistakes sample UI for live AI.
export default function BackendNotice({ phaseText }) {
  return (
    <div className="notice" role="note">
      <Info size={19} />
      <p>
        <strong>UI preview only.</strong> {phaseText} Sample data is shown for
        design purposes — no backend, database or AI call is made in Phase 2.
      </p>
    </div>
  );
}
