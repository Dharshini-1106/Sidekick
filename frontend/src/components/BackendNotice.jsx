import { Info } from "lucide-react";

// Honest labelling banner (updated Phase 14): sample figures on preview
// pages are layout data only and are never presented as real records.
export default function BackendNotice({ phaseText }) {
  return (
    <div className="notice" role="note">
      <Info size={19} />
      <p>
        <strong>Please note:</strong> {phaseText} Anything labelled “sample” is
        design layout data — it is not your real record.
      </p>
    </div>
  );
}
