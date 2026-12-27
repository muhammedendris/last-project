// Renders one recommendation card from the engine (SRS §4.10 dashboard panel).
//
// The backend emits a uniform shape — {type, title, message, severity, link,
// data?} — so a single component serves the dashboard panel, the project
// drawer and any future surface. Type drives the label and accent; severity
// drives the left border.

import { Link } from "react-router-dom";
import Icon from "./Icon.jsx";

const SEVERITY_BORDER = {
  info: "border-l-brand dark:border-l-blue-400",
  warning: "border-l-status-atrisk dark:border-l-amber-400",
  critical: "border-l-status-blocked dark:border-l-rose-400",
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
      className={`rounded-xl border border-slate-200/70 border-l-[3px] bg-slate-50/60 p-4 dark:border-slate-600/50 dark:bg-slate-900/30 ${border}`}
      data-testid="recommendation-card"
      data-rec-type={rec.type}
      data-rec-severity={rec.severity}
    >
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-sm font-medium">{rec.title}</span>
        <span
          className={`rounded px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide ${meta.chip}`}
        >
          {meta.label}
        </span>
      </div>
      <div className="mt-2 flex flex-wrap gap-x-3 gap-y-1 text-[11px] text-slate-500 dark:text-slate-400">
        <span className="capitalize">{rec.severity === "critical" ? "Needs attention now" : rec.severity === "warning" ? "Review soon" : "Suggestion"}</span>
        {rec.data?.project_name && <span>{rec.data.project_name}</span>}
      </div>
      <div className="mt-2 text-xs leading-relaxed text-slate-500">{rec.message}</div>
      {!compact && rec.data?.category && (
        <p className="mt-2 text-xs text-slate-500">
          {Number(rec.data.spent).toLocaleString()} / {Number(rec.data.budget).toLocaleString()} ETB spent ({Number(rec.data.consumed_percent).toFixed(1)}%)
        </p>
      )}
      {!compact && rec.data?.consecutive_present_days && (
        <p className="mt-2 text-xs text-slate-500">Present for {rec.data.consecutive_present_days} consecutive days, through {rec.data.streak_end}.</p>
      )}
      {!compact && rec.data?.alternatives?.length > 0 && (
        <ul className="mt-2 space-y-0.5 border-t border-slate-200 pt-2 dark:border-slate-600">
          {rec.data.alternatives.slice(0, 4).map((alt, index) => (
            <li key={`${alt.supplier}-${index}`} className={`flex justify-between gap-2 text-[11px] ${index === 0 ? "font-medium text-slate-700 dark:text-slate-200" : "text-slate-500"}`}>
              <span className="truncate">{alt.supplier}</span>
              <span className="shrink-0 tabular-nums">
                {Number(alt.avg_cost).toLocaleString()} ETB · {alt.purchases} purchase{alt.purchases === 1 ? "" : "s"}
              </span>
            </li>
          ))}
        </ul>
      )}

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
      {rec.link?.startsWith("/") && !rec.link.startsWith("//") && (
        <Link to={rec.link} className="section-link mt-3 inline-flex min-h-9 items-center">
          {({ budget: "Review budget", material: "Review stock", supplier: "Review suppliers", workforce: "Review workforce", billing: "Review plan" })[rec.type] || "View details"} <Icon name="arrowRight" className="ml-1 h-3.5 w-3.5 shrink-0" />
        </Link>
      )}
    </div>
  );
}
