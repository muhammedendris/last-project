import { usePlatformSystem } from "../api/platform.js";
import Icon from "../components/ui/Icon.jsx";
import { PlatformLoadState } from "../components/platform/PlatformControls.jsx";

const LABELS = { environment: "Environment", currency: "Default currency", timezone: "Time zone", database: "Database engine", cache: "Cache mode", email: "Email delivery", secure_cookies: "Secure session cookies", access_token_minutes: "Access token lifetime (minutes)", refresh_token_days: "Refresh token lifetime (days)", background_jobs: "Background processing" };

export default function PlatformSystem() {
  const query = usePlatformSystem();
  return <div className="space-y-5">
    <div className="page-header"><div><h1>System status</h1><p className="text-sm text-slate-500">Live dependency checks and current platform configuration.</p></div><button className="btn-ghost" onClick={() => query.refetch()} disabled={query.isFetching}><Icon name="chart" className="h-4 w-4" />{query.isFetching ? "Checking…" : "Run checks"}</button></div>
    <PlatformLoadState query={query} noun="system status" />
    {query.data && !query.error && <>
      <p className="text-xs text-slate-500" role="status">Last checked {new Date(query.data.checked_at).toLocaleString()} · {query.data.status === "healthy" ? "Database and cache are responding" : "A dependency needs attention"}</p>
      <div className="grid gap-4 sm:grid-cols-2">{query.data.checks.map((check) => <section key={check.name} className="card"><div className="flex items-center gap-3"><Icon name={check.status === "healthy" ? "badgeCheck" : "close"} className={`h-6 w-6 ${check.status === "healthy" ? "text-emerald-600" : "text-rose-600"}`} /><h2 className="font-semibold">{check.name}</h2></div><p className="mt-3 text-sm capitalize">{check.status}</p><p className="mt-1 text-xs text-slate-500">Response time: {check.latency_ms} ms</p></section>)}</div>
      <section className="card"><h2 className="mb-4 font-semibold">Deployment configuration</h2><dl className="grid gap-x-8 gap-y-4 sm:grid-cols-2">{Object.entries(query.data.configuration).map(([key, value]) => <div key={key}><dt className="text-xs text-slate-500">{LABELS[key] || key}</dt><dd className="mt-1 break-words text-sm font-medium">{typeof value === "boolean" ? (value ? "Enabled" : "Disabled") : value}</dd></div>)}</dl><p className="mt-5 border-t border-slate-100 pt-3 text-xs text-slate-500 dark:border-slate-700">Critical configuration is maintained in deployment configuration files. Subscription prices and quotas can be changed under Subscription tiers.</p></section>
      <section className="card"><h2 className="font-semibold">Backup and recovery</h2><p className="mt-2 text-sm text-slate-500">Backup status is not monitored by this dashboard. The SRS requires daily database backups and at least seven days of point-in-time recovery. Check your database backup service and restore records to verify coverage.</p></section>
    </>}
  </div>;
}
