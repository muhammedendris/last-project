import { formatNumber } from "../../utils/format.js";
import Icon from "./Icon.jsx";

// KPI tile with a large numeral and optional trend, per SRS §4.10.
export default function KpiTile({ label, value, suffix = "", trend, tone = "brand", icon = "chart", hint }) {
  const iconClasses = {
    brand: "bg-brand-50 text-brand dark:bg-blue-500/10 dark:text-blue-300",
    healthy: "bg-emerald-50 text-emerald-600 dark:bg-emerald-500/10 dark:text-emerald-300",
    atrisk: "bg-amber-50 text-amber-700 dark:bg-amber-500/10 dark:text-amber-300",
    blocked: "bg-rose-50 text-rose-600 dark:bg-rose-500/10 dark:text-rose-300",
  };
  return (
    <div className="card metric-card">
      <div className="flex items-center justify-between gap-3">
        <span className="text-xs font-medium text-slate-500 dark:text-slate-400">{label}</span>
        <span className={`metric-icon ${iconClasses[tone] || iconClasses.brand}`}><Icon name={icon} className="h-5 w-5" /></span>
      </div>
      <div className="flex flex-wrap items-end gap-2">
        <span className="min-w-0 text-3xl font-semibold tracking-tight text-slate-900 dark:text-white sm:text-[34px]">
          {typeof value === "number" ? formatNumber(value) : value}
          {suffix && <span className="ml-0.5 text-xl font-medium text-slate-400">{suffix}</span>}
        </span>
        {trend != null && (
          <span className={`mb-1 text-xs font-medium ${trend >= 0 ? "text-status-healthy" : "text-status-blocked"}`}>
            {trend >= 0 ? "▲" : "▼"} {Math.abs(trend)}%
          </span>
        )}
      </div>
      {hint && <span className="-mt-2 text-[11px] text-slate-500 dark:text-slate-400">{hint}</span>}
    </div>
  );
}
