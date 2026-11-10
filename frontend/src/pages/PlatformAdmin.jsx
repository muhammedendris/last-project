import { useMemo, useState } from "react";
import {
  useActivateTenant,
  useAssignPlan,
  useOnboardTenant,
  usePlatformActivity,
  usePlatformMetrics,
  usePlatformPlans,
  usePlatformTenants,
  useSuspendTenant,
  useTenantUsageById,
  useUpdateTenant,
} from "../api/platform.js";
import { errorMessage } from "../lib/apiClient.js";
import { formatCurrency, formatNumber } from "../utils/format.js";
import ActivityFeed from "../components/platform/ActivityFeed.jsx";
import PlatformKpis from "../components/platform/PlatformKpis.jsx";
import TenantTable from "../components/platform/TenantTable.jsx";
import Drawer from "../components/ui/Drawer.jsx";
import EmptyState from "../components/ui/EmptyState.jsx";
import Spinner from "../components/ui/Spinner.jsx";
import Icon from "../components/ui/Icon.jsx";
import { PlatformPagination } from "../components/platform/PlatformControls.jsx";

const STATUS_FILTERS = [
  { value: "", label: "All statuses" },
  { value: "active", label: "Active" },
  { value: "trialing", label: "Trialing" },
  { value: "past_due", label: "Past due" },
  { value: "canceled", label: "Canceled" },
  { value: "suspended", label: "Suspended" },
];

const TYPE_FILTERS = [
  { value: "", label: "All types" },
  { value: "client", label: "Client (Owner)" },
  { value: "contractor", label: "Contractor" },
  { value: "consultant", label: "Consultant" },
];

const EMPTY_ONBOARD = {
  name: "",
  tenant_type: "client",
  contact_email: "",
  phone: "",
  address: "",
  plan_code: "free",
  admin_full_name: "",
  admin_email: "",
  admin_password: "",
};

export default function PlatformAdmin() {
  const [filters, setFilters] = useState({ search: "", tenant_type: "", status: "", page: 1 });
  const [onboardOpen, setOnboardOpen] = useState(false);
  const [onboardForm, setOnboardForm] = useState(EMPTY_ONBOARD);
  // One of: null | {mode: "plan"|"edit"|"usage"|"suspend", tenant}
  const [dialog, setDialog] = useState(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const { data: metrics, isLoading: metricsLoading, error: metricsError, refetch: reloadMetrics } = usePlatformMetrics();
  const { data: tenantPage, isLoading: tenantsLoading, error: tenantsError, refetch: reloadTenants } = usePlatformTenants(filters);
  const { data: activity, isLoading: activityLoading, error: activityError, refetch: reloadActivity } = usePlatformActivity(20);
  const { data: plans } = usePlatformPlans();

  const onboard = useOnboardTenant();
  const updateTenant = useUpdateTenant();
  const suspend = useSuspendTenant();
  const activate = useActivateTenant();
  const assignPlan = useAssignPlan();

  const tenants = tenantPage?.results || [];
  const planList = useMemo(() => (plans || []).filter((plan) => plan.is_active), [plans]);
  const busyId = suspend.isPending ? suspend.variables?.id : activate.isPending ? activate.variables : null;

  const setFilter = (k) => (e) => setFilters((f) => ({ ...f, [k]: e.target.value, page: 1 }));
  const setOnboardField = (k) => (e) =>
    setOnboardForm((f) => ({ ...f, [k]: e.target.value }));

  function flash(message) {
    setNotice(message);
    setError("");
    window.setTimeout(() => setNotice(""), 5000);
  }

  async function run(promise, successMessage, fallback) {
    setError("");
    try {
      await promise;
      flash(successMessage);
      return true;
    } catch (err) {
      setError(errorMessage(err, fallback));
      return false;
    }
  }

  async function submitOnboard(e) {
    e.preventDefault();
    const ok = await run(
      onboard.mutateAsync(onboardForm),
      `${onboardForm.name} onboarded. Its administrator can sign in now.`,
      "Could not onboard the tenant."
    );
    if (ok) {
      setOnboardForm(EMPTY_ONBOARD);
      setOnboardOpen(false);
    }
  }

  if (metricsError) return <EmptyState title="Platform overview is unavailable" message={errorMessage(metricsError)} action={<button className="btn-primary mt-2" onClick={() => reloadMetrics()}>Try again</button>} />;
  if (metricsLoading || !metrics) {
    return (
      <div className="flex h-64 items-center justify-center text-brand">
        <Spinner className="h-8 w-8" />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-xl font-semibold sm:text-2xl">Platform administration</h1>
            <span className="rounded bg-brand/10 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-brand">
              Super Admin
            </span>
          </div>
          <p className="text-sm text-slate-500">
            Tenant accounts, subscriptions and platform health across all organisations.
          </p>
        </div>
        <button
          className="btn-primary w-full shrink-0 sm:w-auto"
          onClick={() => setOnboardOpen(true)}
        >
          <Icon name="plus" className="h-4 w-4" /> Onboard Tenant
        </button>
      </div>

      {notice && (
        <div className="rounded-lg bg-emerald-50 px-3 py-2 text-sm text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-300">
          {notice}
        </div>
      )}
      {error && (
        <div className="rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700 dark:bg-rose-950/40 dark:text-rose-300">
          {error}
        </div>
      )}

      <PlatformKpis metrics={metrics} />

      {/* Tenants + activity */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        {/* `min-w-0` on the grid child is what lets the tenant table scroll
            inside its own box rather than widening the whole grid track. */}
        <section className="min-w-0 space-y-4 xl:col-span-2">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <h2 className="font-semibold">
              Tenants{" "}
              <span className="text-sm font-normal text-slate-400">
                ({formatNumber(tenantPage?.count ?? 0)})
              </span>
            </h2>
            {/* Search takes the full row on a phone; the two selects share the
                next row. Fixed widths only kick in from `sm` up, where there is
                room for all three side by side. */}
            <div className="grid grid-cols-2 gap-2 sm:flex sm:flex-wrap">
              <input
                className="input col-span-2 h-9 sm:w-44"
                placeholder="Search name or email…"
                aria-label="Search tenants"
                value={filters.search}
                onChange={setFilter("search")}
              />
              <select
                className="input h-9 min-w-0 sm:w-36"
                aria-label="Filter by tenant type"
                value={filters.tenant_type}
                onChange={setFilter("tenant_type")}
              >
                {TYPE_FILTERS.map((o) => (
                  <option key={o.value} value={o.value}>{o.label}</option>
                ))}
              </select>
              <select
                className="input h-9 min-w-0 sm:w-36"
                aria-label="Filter by status"
                value={filters.status}
                onChange={setFilter("status")}
              >
                {STATUS_FILTERS.map((o) => (
                  <option key={o.value} value={o.value}>{o.label}</option>
                ))}
              </select>
            </div>
          </div>

          {tenantsError ? <EmptyState title="Could not load tenants" message={errorMessage(tenantsError)} action={<button className="btn-ghost mt-2" onClick={() => reloadTenants()}>Try again</button>} /> : tenantsLoading && !tenantPage ? (
            <div className="flex h-40 items-center justify-center text-brand">
              <Spinner className="h-7 w-7" />
            </div>
          ) : tenants.length === 0 ? (
            <EmptyState
              title="No tenants match"
              message="Adjust the filters, or onboard a new organisation."
            />
          ) : (
            <TenantTable
              tenants={tenants}
              busyId={busyId}
              onEdit={(t) => setDialog({ mode: "edit", tenant: t })}
              onAssignPlan={(t) => setDialog({ mode: "plan", tenant: t })}
              onViewUsage={(t) => setDialog({ mode: "usage", tenant: t })}
              onSuspend={(t) => setDialog({ mode: "suspend", tenant: t })}
              onActivate={(t) =>
                run(
                  activate.mutateAsync(t.id),
                  `${t.name} reactivated.`,
                  "Could not reactivate the tenant."
                )
              }
            />
          )}
          {!tenantsError && <PlatformPagination data={tenantPage} onPage={(page) => setFilters((current) => ({ ...current, page }))} />}
        </section>

        <aside className="space-y-6">
          <div className="card">
            <h2 className="mb-3 font-semibold">Recent platform activity</h2>
            {activityError ? <button className="btn-ghost" onClick={() => reloadActivity()}>Retry activity</button> : <ActivityFeed entries={activity?.results || []} loading={activityLoading} />}
          </div>

          <div className="card">
            <h2 className="mb-3 font-semibold">Plan distribution</h2>
            <ul className="space-y-2">
              {(metrics.plans || []).map((p) => {
                const share = metrics.tenants.active
                  ? Math.round((p.tenants / metrics.tenants.active) * 100)
                  : 0;
                return (
                  <li key={p.code}>
                    <div className="flex items-baseline justify-between text-sm">
                      <span className="font-medium">{p.name}</span>
                      <span className="text-slate-500">
                        {formatNumber(p.tenants)}
                        <span className="ml-1 text-xs text-slate-400">
                          {Number(p.price_monthly) > 0
                            ? `· ${formatCurrency(p.price_monthly)}/mo`
                            : "· free"}
                        </span>
                      </span>
                    </div>
                    <div
                      className="mt-1 h-1.5 overflow-hidden rounded-full bg-slate-100 dark:bg-slate-700"
                      role="img"
                      aria-label={`${p.name}: ${p.tenants} tenants, ${share}% of active`}
                    >
                      <div className="h-full rounded-full bg-brand" style={{ width: `${share}%` }} />
                    </div>
                  </li>
                );
              })}
            </ul>
            <p className="mt-3 border-t border-slate-100 pt-3 text-xs text-slate-400 dark:border-slate-700">
              ARR at current MRR: {formatCurrency(metrics.revenue.arr)}
            </p>
          </div>
        </aside>
      </div>

      {/* Onboard drawer */}
      <Drawer open={onboardOpen} onClose={() => setOnboardOpen(false)} title="Onboard tenant">
        {error && (
          <div className="mb-4 rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700">{error}</div>
        )}
        <form onSubmit={submitOnboard} className="space-y-4">
          <div>
            <label className="label" htmlFor="t-name">Organisation name *</label>
            <input id="t-name" className="input" required value={onboardForm.name}
              onChange={setOnboardField("name")} />
          </div>
          <div>
            <label className="label" htmlFor="t-type">Organisation type *</label>
            <select id="t-type" className="input" required value={onboardForm.tenant_type}
              onChange={setOnboardField("tenant_type")}>
              {TYPE_FILTERS.filter((o) => o.value).map((o) => (
                <option key={o.value} value={o.value}>{o.label}</option>
              ))}
            </select>
            <p className="mt-1 text-xs text-slate-500">
              Determines which roles this tenant's users may hold. It cannot be changed later.
            </p>
          </div>
          <div>
            <label className="label" htmlFor="t-plan">Starting plan</label>
            <select id="t-plan" className="input" value={onboardForm.plan_code}
              onChange={setOnboardField("plan_code")}>
              {planList.map((p) => (
                <option key={p.code} value={p.code}>
                  {p.name}
                  {Number(p.price_monthly) > 0 ? ` — ${formatCurrency(p.price_monthly)}/mo` : " — free"}
                </option>
              ))}
            </select>
            <p className="mt-1 text-xs text-slate-500">
              A paid plan selected here is granted directly — no payment is taken.
            </p>
          </div>
          <div>
            <label className="label" htmlFor="t-email">Contact email</label>
            <input id="t-email" className="input" type="email" value={onboardForm.contact_email}
              onChange={setOnboardField("contact_email")} />
          </div>
          <div>
            <label className="label" htmlFor="t-phone">Phone</label>
            <input id="t-phone" className="input" value={onboardForm.phone}
              onChange={setOnboardField("phone")} />
          </div>

          <div className="border-t border-slate-100 pt-4 dark:border-slate-700">
            <h3 className="mb-3 text-sm font-semibold">First administrator</h3>
            <div className="space-y-4">
              <div>
                <label className="label" htmlFor="a-name">Full name *</label>
                <input id="a-name" className="input" required value={onboardForm.admin_full_name}
                  onChange={setOnboardField("admin_full_name")} />
              </div>
              <div>
                <label className="label" htmlFor="a-email">Email *</label>
                <input id="a-email" className="input" type="email" required
                  value={onboardForm.admin_email} onChange={setOnboardField("admin_email")} />
              </div>
              <div>
                <label className="label" htmlFor="a-pw">Temporary password *</label>
                <input id="a-pw" className="input" type="password" minLength={8} required
                  value={onboardForm.admin_password} onChange={setOnboardField("admin_password")} />
                <p className="mt-1 text-xs text-slate-500">
                  At least 8 characters. They can change it from their profile after signing in.
                </p>
              </div>
            </div>
          </div>

          <button type="submit" className="btn-primary w-full" disabled={onboard.isPending}>
            {onboard.isPending ? <Spinner /> : "Onboard tenant"}
          </button>
        </form>
      </Drawer>

      {dialog && (
        <TenantDialog
          dialog={dialog}
          error={error}
          plans={planList}
          onClose={() => setDialog(null)}
          onSuspend={async (reason) => {
            const ok = await run(
              suspend.mutateAsync({ id: dialog.tenant.id, reason }),
              `${dialog.tenant.name} suspended. No data was removed.`,
              "Could not suspend the tenant."
            );
            if (ok) setDialog(null);
          }}
          onAssignPlan={async (planCode) => {
            const ok = await run(
              assignPlan.mutateAsync({ id: dialog.tenant.id, plan_code: planCode }),
              `${dialog.tenant.name} moved onto the ${planCode} plan.`,
              "Could not change the plan."
            );
            if (ok) setDialog(null);
          }}
          onEdit={async (payload) => {
            const ok = await run(
              updateTenant.mutateAsync({ id: dialog.tenant.id, ...payload }),
              `${dialog.tenant.name} updated.`,
              "Could not update the tenant."
            );
            if (ok) setDialog(null);
          }}
          pending={suspend.isPending || assignPlan.isPending || updateTenant.isPending}
        />
      )}
    </div>
  );
}

/** Per-row dialog: suspend, change plan, edit contact details, or view usage. */
function TenantDialog({ dialog, plans, onClose, onSuspend, onAssignPlan, onEdit, pending, error }) {
  const { mode, tenant } = dialog;
  const [reason, setReason] = useState("");
  const [planCode, setPlanCode] = useState(tenant.plan_code || "free");
  const [details, setDetails] = useState({
    contact_email: tenant.contact_email || "",
    phone: tenant.phone || "",
    address: tenant.address || "",
  });
  const usage = useTenantUsageById(mode === "usage" ? tenant.id : null);

  const TITLES = {
    suspend: `Suspend ${tenant.name}`,
    plan: `Change plan — ${tenant.name}`,
    edit: `Edit ${tenant.name}`,
    usage: `Usage — ${tenant.name}`,
  };

  return (
    <Drawer open onClose={onClose} title={TITLES[mode]}>
      {error && <p role="alert" className="mb-4 rounded-lg bg-rose-50 p-3 text-sm text-rose-700 dark:bg-rose-950/40 dark:text-rose-300">{error}</p>}
      {mode === "suspend" && (
        <div className="space-y-4">
          <div className="rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-800 dark:bg-amber-950/40 dark:text-amber-200">
            Suspending blocks the workspace for all {formatNumber(tenant.user_count)} of its users.
            Nothing is deleted — its {formatNumber(tenant.project_count)} project(s) and all records
            stay intact, and you can reactivate at any time.
          </div>
          <div>
            <label className="label" htmlFor="s-reason">Reason (recorded in the audit log)</label>
            <textarea id="s-reason" className="input" rows={3} value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="e.g. non-payment after 30 days" />
          </div>
          <button
            className="w-full rounded-lg bg-rose-600 px-4 py-2 text-sm font-medium text-white hover:bg-rose-700 disabled:opacity-50"
            disabled={pending}
            onClick={() => onSuspend(reason)}
          >
            {pending ? <Spinner /> : "Suspend tenant"}
          </button>
        </div>
      )}

      {mode === "plan" && (
        <div className="space-y-4">
          <div className="rounded-lg bg-slate-50 px-3 py-2 text-sm dark:bg-slate-700/40">
            Currently on <strong>{tenant.plan_name || "no plan"}</strong>
            {tenant.subscription_status ? ` (${tenant.subscription_status})` : ""}.
          </div>
          <div>
            <label className="label" htmlFor="p-plan">New plan</label>
            <select id="p-plan" className="input" value={planCode}
              onChange={(e) => setPlanCode(e.target.value)}>
              {tenant.plan_code && !plans.some((plan) => plan.code === tenant.plan_code) && <option value={tenant.plan_code} disabled>{tenant.plan_name} (retired)</option>}
              {plans.map((p) => (
                <option key={p.code} value={p.code}>
                  {p.name}
                  {Number(p.price_monthly) > 0 ? ` — ${formatCurrency(p.price_monthly)}/mo` : " — free"}
                </option>
              ))}
            </select>
            <p className="mt-1 text-xs text-slate-500">
              Granted directly, with no payment taken — the tenant is not sent to checkout.
              Quota limits change immediately.
            </p>
          </div>
          <button className="btn-primary w-full" disabled={pending || planCode === tenant.plan_code}
            onClick={() => onAssignPlan(planCode)}>
            {pending ? <Spinner /> : "Apply plan"}
          </button>
        </div>
      )}

      {mode === "edit" && (
        <form
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            onEdit(details);
          }}
        >
          <div>
            <label className="label" htmlFor="e-email">Contact email</label>
            <input id="e-email" className="input" type="email" value={details.contact_email}
              onChange={(e) => setDetails((d) => ({ ...d, contact_email: e.target.value }))} />
          </div>
          <div>
            <label className="label" htmlFor="e-phone">Phone</label>
            <input id="e-phone" className="input" value={details.phone}
              onChange={(e) => setDetails((d) => ({ ...d, phone: e.target.value }))} />
          </div>
          <div>
            <label className="label" htmlFor="e-address">Address</label>
            <input id="e-address" className="input" value={details.address}
              onChange={(e) => setDetails((d) => ({ ...d, address: e.target.value }))} />
          </div>
          <p className="text-xs text-slate-500">
            Organisation type is fixed after onboarding, since existing users' roles depend on it.
          </p>
          <button type="submit" className="btn-primary w-full" disabled={pending}>
            {pending ? <Spinner /> : "Save changes"}
          </button>
        </form>
      )}

      {mode === "usage" && (
        <div className="space-y-4">
          {usage.isLoading ? (
            <div className="flex h-32 items-center justify-center text-brand"><Spinner /></div>
          ) : usage.data ? (
            <>
              <div className="rounded-lg bg-slate-50 px-3 py-2 text-sm dark:bg-slate-700/40">
                {usage.data.plan_name} plan · {usage.data.status}
              </div>
              {["projects", "users", "storage_mb"].map((key) => {
                const row = usage.data[key];
                if (!row) return null;
                const label = key === "storage_mb" ? "Storage (MB)" : key;
                const pct = row.limit ? Math.min(100, Math.round((row.used / row.limit) * 100)) : 0;
                return (
                  <div key={key}>
                    <div className="flex items-baseline justify-between text-sm">
                      <span className="font-medium capitalize">{label}</span>
                      <span className="text-slate-500">
                        {formatNumber(row.used)} / {row.limit == null ? "unlimited" : formatNumber(row.limit)}
                      </span>
                    </div>
                    <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-slate-100 dark:bg-slate-700">
                      <div
                        className={`h-full rounded-full ${pct >= 90 ? "bg-status-blocked" : "bg-brand"}`}
                        style={{ width: `${row.limit == null ? 4 : pct}%` }}
                      />
                    </div>
                  </div>
                );
              })}
              <p className="border-t border-slate-100 pt-3 text-xs text-slate-400 dark:border-slate-700">
                Counts and limits only. Platform administration does not include access to a
                tenant's project records.
              </p>
            </>
          ) : (
            <p className="text-sm text-slate-400">Could not load usage.</p>
          )}
        </div>
      )}
    </Drawer>
  );
}
