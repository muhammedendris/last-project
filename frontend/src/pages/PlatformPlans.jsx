import { useState } from "react";
import { usePlatformPlans, useUpdatePlatformPlan } from "../api/platform.js";
import { errorMessage } from "../lib/apiClient.js";
import { formatNumber } from "../utils/format.js";
import Drawer from "../components/ui/Drawer.jsx";
import { PlatformLoadState } from "../components/platform/PlatformControls.jsx";

const LIMITS = { max_projects: "Projects", max_users: "Active users", max_storage_mb: "Storage (MB)" };

export default function PlatformPlans() {
  const query = usePlatformPlans();
  const [editing, setEditing] = useState(null);
  const [notice, setNotice] = useState("");
  return <div className="space-y-5">
    <div><h1>Subscription tiers</h1><p className="mt-1 text-sm text-slate-500">Configure prices, capacity and availability for the four subscription tiers.</p></div>
    {notice && <p role="status" className="rounded-lg bg-emerald-50 p-3 text-sm text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-300">{notice}</p>}
    <PlatformLoadState query={query} noun="subscription tiers" />
    {!query.error && <div className="grid gap-4 md:grid-cols-2">{(query.data || []).map((plan) => <section className="card space-y-4" key={plan.id}>
      <div className="flex items-center justify-between gap-3"><h2 className="text-lg font-semibold">{plan.name}</h2><span className={`rounded-full px-2 py-1 text-xs ${plan.is_active ? "bg-emerald-50 text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-300" : "bg-slate-100 text-slate-500 dark:bg-slate-700"}`}>{plan.is_active ? "Available" : "Retired"}</span></div>
      <p className="text-2xl font-semibold">{plan.currency} {formatNumber(plan.price_monthly, 2)}<span className="text-xs font-normal text-slate-500"> / month</span></p>
      <dl className="space-y-2 text-sm">{Object.entries(LIMITS).map(([key, label]) => <div key={key} className="flex justify-between gap-2"><dt className="text-slate-500">{label}</dt><dd>{plan[key] == null ? "Unlimited" : formatNumber(plan[key], 0)}</dd></div>)}</dl>
      <div className="flex items-center justify-between gap-3 border-t border-slate-100 pt-3 dark:border-slate-700"><span className="text-xs text-slate-500">{plan.subscriber_count} subscribed organisations</span><button className="btn-ghost" onClick={() => setEditing(plan)} aria-label={`Edit ${plan.name} tier`}>Edit tier</button></div>
    </section>)}</div>}
    {editing && <PlanEditor plan={editing} onClose={() => setEditing(null)} onSaved={() => { setNotice("Subscription tier updated."); setEditing(null); }} />}
  </div>;
}

function PlanEditor({ plan, onClose, onSaved }) {
  const [form, setForm] = useState({ name: plan.name, price_monthly: plan.price_monthly, is_active: plan.is_active,
    max_projects: plan.max_projects ?? "", max_users: plan.max_users ?? "", max_storage_mb: plan.max_storage_mb ?? "" });
  const [error, setError] = useState("");
  const update = useUpdatePlatformPlan();
  const set = (key, value) => setForm((current) => ({ ...current, [key]: value }));
  async function submit(event) {
    event.preventDefault(); setError("");
    const payload = { id: plan.id, ...form };
    for (const key of Object.keys(LIMITS)) payload[key] = form[key] === "" ? null : Number(form[key]);
    try { await update.mutateAsync(payload); onSaved(); } catch (err) { setError(errorMessage(err)); }
  }
  return <Drawer open title={`Edit ${plan.name} tier`} onClose={onClose}><form className="space-y-4" onSubmit={submit}>
    {error && <p role="alert" className="text-sm text-rose-600">{error}</p>}
    <div><label className="label" htmlFor="tier-name">Tier name</label><input id="tier-name" className="input" required value={form.name} onChange={(event) => set("name", event.target.value)} /></div>
    <div><label className="label" htmlFor="tier-price">Monthly price ({plan.currency})</label><input id="tier-price" className="input" type="number" required min="0" step="0.01" disabled={plan.code === "free"} value={form.price_monthly} onChange={(event) => set("price_monthly", event.target.value)} /></div>
    {Object.entries(LIMITS).map(([key, label]) => <div key={key}><label className="label" htmlFor={`tier-${key}`}>{label} limit</label><input id={`tier-${key}`} className="input" type="number" min={key === "max_users" ? 1 : 0} step="1" value={form[key]} placeholder="Unlimited" onChange={(event) => set(key, event.target.value)} /><p className="mt-1 text-xs text-slate-500">Leave blank for unlimited.</p></div>)}
    <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={form.is_active} disabled={plan.code === "free"} onChange={(event) => set("is_active", event.target.checked)} />Available for new subscriptions</label>
    <p className="rounded-lg bg-amber-50 p-3 text-sm text-amber-800 dark:bg-amber-950/40 dark:text-amber-200">Capacity limits apply to all {plan.subscriber_count} subscribed organisations immediately. Existing records are retained. Price changes affect future checkouts; payments already in progress keep their quoted amount.</p>
    <p className="text-xs text-slate-500">Retiring a tier hides it from new subscriptions and keeps existing subscribers. External billing agreements are managed with the payment provider.</p>
    <button className="btn-primary w-full" disabled={update.isPending}>{update.isPending ? "Saving…" : "Save tier"}</button>
  </form></Drawer>;
}
