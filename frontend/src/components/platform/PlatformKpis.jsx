import { formatCurrency, formatNumber } from "../../utils/format.js";
import Icon from "../ui/Icon.jsx";

// One KPI card. Distinct from the tenant-facing KpiTile: these carry an icon,
// a sub-line breakdown and an optional delta, which is what makes a platform
// summary row readable at a glance.
function MetricCard({ label, value, sub, icon, tone = "brand", delta }) {
  const TONES = {
    brand: "bg-brand/10 text-brand dark:bg-brand/20",
    healthy: "bg-emerald-100 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300",
    atrisk: "bg-amber-100 text-amber-700 dark:bg-amber-500/15 dark:text-amber-300",
    gold: "bg-gold/15 text-gold-600 dark:bg-gold/20 dark:text-gold",
  };
  return (
    <div className="card flex items-start justify-between gap-3">
      <div className="min-w-0">
        <div className="text-sm text-slate-500 dark:text-slate-400">{label}</div>
        <div className="mt-1 truncate text-2xl font-semibold sm:text-3xl">{value}</div>
        {sub && <div className="mt-1 truncate text-xs text-slate-400">{sub}</div>}
        {delta != null && delta !== 0 && (
          <div className="mt-1 text-xs font-medium text-status-healthy">
            +{formatNumber(delta)} in the last 30 days
          </div>
        )}
      </div>
      <span className={`flex h-10 w-10 flex-shrink-0 items-center justify-center rounded-lg ${TONES[tone]}`}>
        <Icon name={icon} className="h-5 w-5" />
      </span>
    </div>
  );
}

/** The four summary KPI cards across the top of the Super Admin dashboard. */
export default function PlatformKpis({ metrics }) {
  const t = metrics.tenants;
  const r = metrics.revenue;
  const byType = t.by_type || {};

  return (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
      <MetricCard
        label="Total tenants"
        value={formatNumber(t.total)}
        sub={`${byType.client || 0} client · ${byType.contractor || 0} contractor · ${byType.consultant || 0} consultant`}
        delta={t.new_last_30_days}
        icon="building"
        tone="brand"
      />
      <MetricCard
        label="Active tenants"
        value={formatNumber(t.active)}
        sub={t.suspended > 0 ? `${formatNumber(t.suspended)} suspended` : "None suspended"}
        icon="badgeCheck"
        tone={t.suspended > 0 ? "atrisk" : "healthy"}
      />
      <MetricCard
        label="Active projects"
        value={formatNumber(metrics.projects.active)}
        sub={`${formatNumber(metrics.projects.total)} total across the platform`}
        icon="chart"
        tone="brand"
      />
      <MetricCard
        label="Monthly recurring revenue"
        value={formatCurrency(r.mrr)}
        sub={`${formatNumber(r.paying_tenants)} paying · ${formatNumber(r.trialing_tenants)} trialing${
          r.past_due_tenants > 0 ? ` · ${formatNumber(r.past_due_tenants)} past due` : ""
        }`}
        icon="card"
        tone="gold"
      />
    </div>
  );
}
