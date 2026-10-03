import { formatNumber } from "../../utils/format.js";

// KPI tile with a large numeral and optional trend, per SRS §4.10.
export default function KpiTile({ label, value, suffix = "", trend, tone = "brand" }) {
  const toneClasses = {
    brand: "text-brand",
    healthy: "text-status-healthy",
    atrisk: "text-status-atrisk",
    blocked: "text-status-blocked",
  };
  return (
    <div className="card flex flex-col gap-1">
      <span className="text-sm text-slate-500 dark:text-slate-400">{label}</span>
      <div className="flex items-end gap-2">
        <span className={`text-3xl font-semibold ${toneClasses[tone] || "text-brand"}`}>
          {typeof value === "number" ? formatNumber(value) : value}
          {suffix}
        </span>
        {trend != null && (
          <span className={`mb-1 text-xs font-medium ${trend >= 0 ? "text-status-healthy" : "text-status-blocked"}`}>
            {trend >= 0 ? "▲" : "▼"} {Math.abs(trend)}%
          </span>
        )}
      </div>
    </div>
  );
}
