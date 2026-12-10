// One labelled progress bar. `tone` picks the colour class (blue default).
export default function ProgressBar({ label, value, tone = "", showValue = true }) {
  const safeValue = Math.max(0, Math.min(100, Number(value) || 0));
  return (
    <div className="progress-row">
      <div className="progress-row-head">
        <span>{label}</span>
        {showValue && <span>{safeValue}%</span>}
      </div>
      <div className="progress-track" role="progressbar" aria-valuenow={safeValue} aria-valuemin="0" aria-valuemax="100">
        <div className={`progress-fill ${tone}`} style={{ width: `${safeValue}%` }} />
      </div>
    </div>
  );
}
