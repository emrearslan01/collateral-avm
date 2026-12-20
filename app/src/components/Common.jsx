// Small building blocks shared by the pages.
export function Loading({ text = "Loading data…" }) {
  return <div className="loading" role="status"><div className="spinner" />{text}</div>;
}

export function LoadError({ error }) {
  return <div className="card error" role="alert">Something went wrong: {error.message}</div>;
}

export function Kpi({ label, value, note }) {
  return (
    <div className="card">
      <div className="kpi-label">{label}</div>
      <div className="kpi-value">{value}</div>
      {note && <div className="kpi-note">{note}</div>}
    </div>
  );
}

export function Segmented({ options, value, onChange, label }) {
  return (
    <div className="segmented" role="group" aria-label={label}>
      {options.map(([key, text]) => (
        <button key={key} type="button" aria-pressed={value === key} onClick={() => onChange(key)}>{text}</button>
      ))}
    </div>
  );
}

// Tooltip box used by all charts
export function TooltipBox({ title, rows }) {
  return (
    <div style={{ background: "#fffdf8", border: "1px solid #d9d2c3", borderRadius: 6, padding: "6px 10px", fontSize: 13,
                  boxShadow: "0 2px 8px rgba(28,26,23,0.10)" }}>
      {title && <div style={{ fontWeight: 650, marginBottom: 2 }}>{title}</div>}
      {rows.map(([name, value]) => (
        <div key={name} style={{ display: "flex", justifyContent: "space-between", gap: 16 }}>
          <span style={{ color: "#6b655b" }}>{name}</span><span className="num">{value}</span>
        </div>
      ))}
    </div>
  );
}
