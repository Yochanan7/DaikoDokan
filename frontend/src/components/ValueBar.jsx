export default function ValueBar({ label, displayValue, ratio, tone = "ink" }) {
  return (
    <div className="value-bar">
      <div className="value-bar-label" title={`${label} · ${displayValue}`}>
        <span>{label}</span>
        <strong>{displayValue}</strong>
      </div>
      <div className="bar-track" aria-hidden="true">
        <div className={`bar-fill ${tone}`} style={{ width: `${ratio * 100}%` }} />
      </div>
    </div>
  );
}
