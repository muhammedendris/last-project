import { usePlatformSubscriptions, usePlatformPlans } from "../api/platform.js";
import { formatNumber, formatDate } from "../utils/format.js";
import { FilterSelect, PlatformLoadState, PlatformPagination, usePlatformFilters } from "../components/platform/PlatformControls.jsx";
import EmptyState from "../components/ui/EmptyState.jsx";

export default function PlatformSubscriptions() {
  const { filters, change, search, setSearch } = usePlatformFilters();
  const query = usePlatformSubscriptions(filters);
  const plans = usePlatformPlans();
  return <div className="space-y-5">
    <div><h1>Subscription tracking</h1><p className="mt-1 text-sm text-slate-500">Review subscription status, payment providers and renewal dates across organisations.</p></div>
    <div className="card grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
      <label className="text-xs font-medium text-slate-500">Search organisations<input className="input mt-1" aria-label="Search subscriptions" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Name or contact email" /></label>
      <FilterSelect label="Subscription status" value={filters.status} onChange={(value) => change("status", value)}><option value="">All statuses</option>{["active", "trialing", "past_due", "canceled"].map((value) => <option key={value} value={value}>{value.replace("_", " ")}</option>)}</FilterSelect>
      <FilterSelect label="Payment provider" value={filters.provider} onChange={(value) => change("provider", value)}><option value="">All providers</option><option value="chapa">Chapa</option><option value="stripe">Stripe</option><option value="manual">Manual / granted</option></FilterSelect>
      <FilterSelect label="Subscription tier" value={filters.plan} onChange={(value) => change("plan", value)}><option value="">All tiers</option>{(plans.data || []).map((plan) => <option key={plan.id} value={plan.id}>{plan.name}</option>)}</FilterSelect>
    </div>
    <PlatformLoadState query={query} noun="subscriptions" />
    {!query.isLoading && !query.error && (query.data?.results.length ? <>
      <div className="card table-scroll p-0"><table className="min-w-full text-sm"><thead><tr className="border-b border-slate-100 text-left text-slate-500 dark:border-slate-700">{["Organisation", "Tier", "Status", "Provider", "Period ends"].map((label) => <th className="px-4 py-3" key={label}>{label}</th>)}</tr></thead><tbody>
        {query.data.results.map((item) => <tr className="border-b border-slate-100 last:border-0 dark:border-slate-700" key={item.id}>
          <td className="px-4 py-3 font-medium">{item.tenant_name}{!item.tenant_active && <p className="text-xs font-normal text-rose-600">Workspace suspended</p>}</td>
          <td className="px-4 py-3">{item.plan_detail.name}<p className="text-xs text-slate-500">{item.plan_detail.currency} {formatNumber(item.plan_detail.price_monthly, 2)} / month</p></td>
          <td className="px-4 py-3 capitalize">{item.status.replace("_", " ")}</td><td className="px-4 py-3 capitalize">{item.provider === "manual" ? "Manual / granted" : item.provider}</td>
          <td className="px-4 py-3">{item.current_period_end ? formatDate(item.current_period_end) : "Not scheduled"}{item.current_period_end && new Date(item.current_period_end) < new Date() && <p className="text-xs text-amber-600">Period ended</p>}</td>
        </tr>)}
      </tbody></table></div><PlatformPagination data={query.data} onPage={(page) => change("page", page)} />
    </> : <EmptyState title="No matching subscriptions" message="Adjust the filters to see other organisations." />)}
  </div>;
}
