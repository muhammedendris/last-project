import { useState } from "react";
import { useBudgetMutation } from "../../api/budget.js";
import { errorMessage } from "../../lib/apiClient.js";
import { formatCurrency } from "../../utils/format.js";
import Drawer from "../ui/Drawer.jsx";

export default function BudgetPlanner({ project, plan }) {
  const savePlan = useBudgetMutation("plans");
  const saveCategory = useBudgetMutation("categories");
  const approve = useBudgetMutation("plans", "approve");
  const [editing, setEditing] = useState(false);
  const [form, setForm] = useState({});
  const [category, setCategory] = useState({ name: "", planned_amount: "" });
  const [error, setError] = useState("");

  function open() { setError(""); setForm({ total_amount: plan?.total_amount ?? project.budget_total ?? "", alert_threshold_percent: plan?.alert_threshold_percent ?? 90 }); setEditing(true); }
  async function submit(event) {
    event.preventDefault(); setError("");
    try { await savePlan.mutateAsync({ ...form, project: project.id, id: plan?.id, row_version: plan?.row_version }); setEditing(false); }
    catch (err) { setError(errorMessage(err)); }
  }
  async function addCategory(event) {
    event.preventDefault(); setError("");
    try { await saveCategory.mutateAsync({ ...category, plan: plan.id }); setCategory({ name: "", planned_amount: "" }); }
    catch (err) { setError(errorMessage(err)); }
  }
  return <div className="card space-y-4">
    <div className="page-header"><div><h3 className="font-semibold">Budget plan</h3><p className="text-sm text-slate-500">{plan ? plan.is_approved ? "Approved for expenditure" : "Draft — approval required before expenditure" : "Set a budget and warning threshold for this project."}</p></div><div className="flex flex-wrap gap-2"><button className="btn-ghost" onClick={open}>{plan ? "Edit plan" : "Create budget plan"}</button>{plan && !plan.is_approved && <button className="btn-primary" disabled={approve.isPending} onClick={async () => { setError(""); try { await approve.mutateAsync({ id: plan.id }); } catch (err) { setError(errorMessage(err)); } }}>Approve budget</button>}</div></div>
    {error && <p role="alert" className="text-sm text-rose-600">{error}</p>}
    {plan && <details><summary className="cursor-pointer text-sm font-medium">Plan budget categories</summary>
      <ul className="mt-3 space-y-2">{plan.categories.map((item) => <li key={item.id} className="flex flex-wrap items-center justify-between gap-2 text-sm"><span>{item.name} · {formatCurrency(item.planned_amount)}</span><button className="text-brand" onClick={() => setCategory({ id: item.id, name: item.name, planned_amount: item.planned_amount })}>Edit</button></li>)}</ul>
      <form onSubmit={addCategory} className="mt-4 flex flex-wrap items-end gap-3"><label className="min-w-0 flex-1"><span className="label">Category name</span><input className="input" required maxLength={60} value={category.name} onChange={(e) => setCategory({ ...category, name: e.target.value })} /></label><label className="min-w-0 flex-1"><span className="label">Planned amount (ETB)</span><input className="input" type="number" min="0" step="0.01" required value={category.planned_amount} onChange={(e) => setCategory({ ...category, planned_amount: e.target.value })} /></label><button className="btn-primary" disabled={saveCategory.isPending}>{category.id ? "Save category" : "Add category"}</button>{category.id && <button className="btn-ghost" type="button" onClick={() => setCategory({ name: "", planned_amount: "" })}>Cancel</button>}</form>
    </details>}
    <Drawer open={editing} onClose={() => setEditing(false)} title={plan ? "Edit budget plan" : "Create budget plan"}><form onSubmit={submit} className="space-y-4">
      {error && <p role="alert" className="text-sm text-rose-600">{error}</p>}
      <label className="block"><span className="label">Total budget (ETB)</span><input className="input" type="number" min="0" step="0.01" required value={form.total_amount ?? ""} onChange={(e) => setForm({ ...form, total_amount: e.target.value })} /></label>
      <label className="block"><span className="label">Warn when budget usage reaches (%)</span><input className="input" type="number" min="0" max="100" required value={form.alert_threshold_percent ?? 90} onChange={(e) => setForm({ ...form, alert_threshold_percent: e.target.value })} /></label>
      <p className="text-xs text-slate-500">Changes to a plan require a fresh approval.</p><button className="btn-primary" disabled={savePlan.isPending}>Save budget plan</button>
    </form></Drawer>
  </div>;
}
