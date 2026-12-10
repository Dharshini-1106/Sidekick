// Big-number card used at the top of Dashboard / Progress.
export default function StatCard({ icon: Icon, value, label, note }) {
  return (
    <div className="card stat-card">
      {Icon && (
        <span className="stat-icon">
          <Icon size={21} />
        </span>
      )}
      <div className="stat-value">{value}</div>
      <div className="stat-label">{label}</div>
      {note && <div className="stat-label">{note}</div>}
    </div>
  );
}
