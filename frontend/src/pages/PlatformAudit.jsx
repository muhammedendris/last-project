import { useState } from "react";
import { usePlatformAudit, usePlatformTenantOptions } from "../api/platform.js";
import { FilterSelect, PlatformLoadState, PlatformPagination, usePlatformFilters } from "../components/platform/PlatformControls.jsx";
import EmptyState from "../components/ui/EmptyState.jsx";
import Drawer from "../components/ui/Drawer.jsx";

const ACTIONS = ["create", "update", "delete", "login", "logout", "approve", "reject", "submit", "transition", "role_change", "suspend", "activate"];
export default function PlatformAudit() {
  const { filters, change, search, setSearch } = usePlatformFilters();
  const query = usePlatformAudit(filters);
  const tenants = usePlatformTenantOptions();
  const [entry, setEntry] = useState(null);
  const timeZone = query.data?.timezone || "Africa/Addis_Ababa";
  const timestamp = (value) => new Date(value).toLocaleString(undefined, { timeZone });
  return <div className="space-y-5">
    <div><h1>Audit log</h1><p className="mt-1 text-sm text-slate-500">Search recorded actions by organisation, actor, date and event. Entries are read-only.</p></div>
    <div className="card grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
      <label className="text-xs font-medium text-slate-500">Search activity<input className="input mt-1" aria-label="Search audit log" placeholder="Actor, organisation or record" value={search} onChange={(event) => setSearch(event.target.value)} /></label>
      <FilterSelect label="Audit organisation" value={filters.tenant} onChange={(value) => change("tenant", value)}><option value="">All organisations</option>{(tenants.data || []).map((tenant) => <option key={tenant.id} value={tenant.id}>{tenant.name}</option>)}</FilterSelect>
      <FilterSelect label="Audit action" value={filters.action} onChange={(value) => change("action", value)}><option value="">All actions</option>{ACTIONS.map((action) => <option value={action} key={action}>{action.replace("_", " ")}</option>)}</FilterSelect>
      <label className="text-xs font-medium text-slate-500">From date<input className="input mt-1" aria-label="From date" type="date" value={filters.start_date || ""} onChange={(event) => change("start_date", event.target.value)} /></label>
      <label className="text-xs font-medium text-slate-500">To date<input className="input mt-1" aria-label="To date" type="date" min={filters.start_date || undefined} value={filters.end_date || ""} onChange={(event) => change("end_date", event.target.value)} /></label>
    </div>
    <p className="text-xs text-slate-500">Timestamps and date filters use {timeZone} time.</p>
    <PlatformLoadState query={query} noun="audit entries" />
    {!query.isLoading && !query.error && (query.data?.results.length ? <>
      <div className="card table-scroll p-0"><table className="min-w-full text-sm"><thead><tr className="border-b border-slate-100 text-left text-slate-500 dark:border-slate-700">{["Time", "Actor", "Organisation", "Action", "Record", "Details"].map((label) => <th key={label} className="px-4 py-3">{label}</th>)}</tr></thead><tbody>
        {query.data.results.map((item) => <tr key={item.id} className="border-b border-slate-100 last:border-0 dark:border-slate-700">
          <td className="whitespace-nowrap px-4 py-3 text-xs">{timestamp(item.created_at)}</td><td className="px-4 py-3">{item.actor_name || "System"}</td><td className="px-4 py-3">{item.tenant_name}</td><td className="px-4 py-3 capitalize">{item.action.replace("_", " ")}</td><td className="px-4 py-3">{item.entity}{item.entity_id ? ` #${item.entity_id}` : ""}</td><td className="px-4 py-3"><button className="btn-ghost" onClick={() => setEntry(item)} aria-label={`View audit entry ${item.id}`}>View</button></td>
        </tr>)}
      </tbody></table></div><PlatformPagination data={query.data} onPage={(page) => change("page", page)} />
    </> : <EmptyState title="No matching audit entries" message="Try another date range, organisation or action." />)}
    {entry && <Drawer open onClose={() => setEntry(null)} title={`Audit entry #${entry.id}`}><dl className="space-y-3 text-sm">{[["Actor", entry.actor_name || "System"], ["Email", entry.actor_email || "Not recorded"], ["Organisation", entry.tenant_name], ["Time", timestamp(entry.created_at)], ["Action", entry.action], ["Record", `${entry.entity} ${entry.entity_id}`], ["IP address", entry.ip_address || "Not recorded"]].map(([label, value]) => <div key={label}><dt className="text-xs text-slate-500">{label}</dt><dd className="break-words">{value}</dd></div>)}</dl><h3 className="mt-5 mb-2 font-medium">Recorded details</h3><pre className="whitespace-pre-wrap break-words rounded-lg bg-slate-50 p-3 text-xs dark:bg-slate-900/40">{JSON.stringify(entry.details, null, 2)}</pre></Drawer>}
  </div>;
}
