// Renders one recommendation card from the engine (SRS §4.10 dashboard panel).
//
// The backend emits a uniform shape — {type, title, message, severity, link,
// data?} — so a single component serves the dashboard panel, the project
// drawer and any future surface. Type drives the label and accent; severity
// drives the left border.

const SEVERITY_BORDER = {
  info: "border-l-brand",
  warning: "border-l-status-atrisk",
  critical: "border-l-status-blocked",
};

// One entry per RecommendationType in apps/recommendations/constants.py —
// keep the two in sync. Colours come from the Tailwind design tokens
// (tailwind.config.js), not raw hex.
const TYPE_META = {
  budget: { label: "Budget", chip: "bg-brand/10 text-brand" },
  material: { label: "Material", chip: "bg-status-atrisk/10 text-status-atrisk" },
  supplier: { label: "Supplier", chip: "bg-gold/20 text-gold-600" },
  workforce: { label: "Workforce", chip: "bg-status-healthy/10 text-status-healthy" },
  billing: { label: "Billing", chip: "bg-brand-100 text-brand-700" },
  ai: { label: "AI", chip: "bg-brand/10 text-brand" },
};

export default function RecommendationCard({ rec, compact = false }) {
  if (!rec) return null;
  const meta = TYPE_META[rec.type] || { label: rec.type, chip: "bg-slate-500/10 text-slate-600" };
  const border = SEVERITY_BORDER[rec.severity] || SEVERITY_BORDER.info;

  return (
    <div
      className={`rounded-lg border-l-4 bg-slate-50 p-3 dark:bg-slate-700/40 ${border}`}
      data-testid="recommendation-card"
      data-rec-type={rec.type}
      data-rec-severity={rec.severity}
    >
      <div className="flex items-center gap-2">
        <span className="text-sm font-medium">{rec.title}</span>
        <span
          className={`rounded px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide ${meta.chip}`}
        >
          {meta.label}
        </span>
      </div>
      <div className="mt-0.5 text-xs text-slate-500">{rec.message}</div>

      {/* Comparables behind a Phase 2 budget estimate — shows the user which
          past projects the figure was derived from, rather than asking them to
          trust a number. */}
      {!compact && rec.data?.comparables?.length > 0 && (
        <ul className="mt-2 space-y-0.5 border-t border-slate-200 pt-2 dark:border-slate-600">
          {rec.data.comparables.slice(0, 3).map((c) => (
            <li key={c.id} className="flex justify-between text-[11px] text-slate-500">
              <span className="truncate pr-2">{c.name}</span>
              <span className="shrink-0 tabular-nums">
                {Number(c.budget_total).toLocaleString()} ·{" "}
                {Math.round(c.similarity * 100)}% match
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
