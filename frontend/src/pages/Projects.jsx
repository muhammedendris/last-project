import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useProjects, useCreateProject } from "../api/projects.js";
import { useBudgetReference } from "../api/insights.js";
import { useUsers } from "../api/users.js";
import { useAuth } from "../context/AuthContext.jsx";
import { errorMessage } from "../lib/apiClient.js";
import { hasRole, ROLES } from "../utils/roles.js";
import { formatCurrency, formatDate } from "../utils/format.js";
import Badge from "../components/ui/Badge.jsx";
import Drawer from "../components/ui/Drawer.jsx";
import EmptyState from "../components/ui/EmptyState.jsx";
import RecommendationCard from "../components/ui/RecommendationCard.jsx";
import Spinner from "../components/ui/Spinner.jsx";

const WRITE_ROLES = [ROLES.CLIENT_ADMIN, ROLES.CONTRACTOR_ADMIN, ROLES.CONTRACTOR_PM];
const EMPTY = { name: "", description: "", location: "", start_date: "", end_date: "", budget_total: "", manager: "", site_engineer: "" };

export default function Projects() {
  const { user } = useAuth();
  const { data, isLoading } = useProjects();
  const createProject = useCreateProject();
  const { data: usersData } = useUsers();
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState(EMPTY);
  const [error, setError] = useState("");

  const canCreate = hasRole(user, WRITE_ROLES);
  const update = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));

  // Debounce the typed budget so the reference lookup fires once the figure
  // settles rather than on every keystroke.
  const [debouncedBudget, setDebouncedBudget] = useState("");
  useEffect(() => {
    const timer = setTimeout(() => setDebouncedBudget(form.budget_total), 500);
    return () => clearTimeout(timer);
  }, [form.budget_total]);

  const { data: budgetRef } = useBudgetReference({
    budget: debouncedBudget,
    location: form.location,
    startDate: form.start_date,
    endDate: form.end_date,
  });

  async function onSubmit(e) {
    e.preventDefault();
    setError("");
    try {
      const payload = {
        ...form,
        budget_total: form.budget_total || null,
        manager: form.manager || null,
        site_engineer: form.site_engineer || null,
      };
      await createProject.mutateAsync(payload);
      setForm(EMPTY);
      setOpen(false);
    } catch (err) {
      setError(errorMessage(err, "Could not create project."));
    }
  }

  const results = data?.results || [];
  const users = usersData?.results || [];
  const valid = form.name && form.start_date && form.end_date;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold">Projects</h1>
          <p className="text-sm text-slate-500">{data?.count ?? 0} project(s)</p>
        </div>
        {canCreate && (
          <button className="btn-primary" onClick={() => setOpen(true)}>+ New Project</button>
        )}
      </div>

      {isLoading ? (
        <div className="flex h-48 items-center justify-center text-brand">
          <Spinner className="h-7 w-7" />
        </div>
      ) : results.length === 0 ? (
        <EmptyState title="No projects yet"
          message="Create your first construction project to start tracking progress, budget and workforce." />
      ) : (
        <div className="card overflow-x-auto p-0">
          <table className="min-w-full text-sm">
            <thead className="border-b border-slate-100 text-left text-slate-500 dark:border-slate-700">
              <tr>
                <th className="px-4 py-3">Code</th>
                <th className="px-4 py-3">Name</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Progress</th>
                <th className="px-4 py-3">Budget</th>
                <th className="px-4 py-3">Timeline</th>
              </tr>
            </thead>
            <tbody>
              {results.map((p) => (
                <tr key={p.id} className="border-b border-slate-50 hover:bg-slate-50 dark:border-slate-700/50 dark:hover:bg-slate-700/30">
                  <td className="px-4 py-3 font-mono text-xs text-slate-500">{p.code}</td>
                  <td className="px-4 py-3 font-medium">
                    <Link to={`/projects/${p.id}`} className="hover:text-brand">{p.name}</Link>
                  </td>
                  <td className="px-4 py-3"><Badge status={p.status} label={p.status_display} /></td>
                  <td className="px-4 py-3">{p.progress_percent}%</td>
                  <td className="px-4 py-3">{p.budget_total ? formatCurrency(p.budget_total) : "—"}</td>
                  <td className="px-4 py-3 text-slate-500">
                    {formatDate(p.start_date)} → {formatDate(p.end_date)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <Drawer open={open} onClose={() => setOpen(false)} title="New Project">
        {error && <div className="mb-4 rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700">{error}</div>}
        <form onSubmit={onSubmit} className="space-y-4">
          <div>
            <label className="label">Project name *</label>
            <input className="input" required value={form.name} onChange={update("name")} />
          </div>
          <div>
            <label className="label">Description</label>
            <textarea className="input" rows={3} value={form.description} onChange={update("description")} />
          </div>
          <div>
            <label className="label">Location</label>
            <input className="input" value={form.location} onChange={update("location")} />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="label">Start date *</label>
              <input className="input" type="date" required value={form.start_date} onChange={update("start_date")} />
            </div>
            <div>
              <label className="label">End date *</label>
              <input className="input" type="date" required value={form.end_date} onChange={update("end_date")} />
            </div>
          </div>
          <div>
            <label className="label">Total budget (ETB)</label>
            <input className="input" type="number" min="0" step="0.01"
              value={form.budget_total} onChange={update("budget_total")} />
          </div>
          {/* Reference-budget card from the recommendation engine, surfaced as
              the budget is entered (SRS §4.10 line 1027). */}
          {budgetRef?.result && <RecommendationCard rec={budgetRef.result} />}
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="label">Manager</label>
              <select className="input" value={form.manager} onChange={update("manager")}>
                <option value="">—</option>
                {users.map((u) => <option key={u.id} value={u.id}>{u.full_name}</option>)}
              </select>
            </div>
            <div>
              <label className="label">Site engineer</label>
              <select className="input" value={form.site_engineer} onChange={update("site_engineer")}>
                <option value="">—</option>
                {users.map((u) => <option key={u.id} value={u.id}>{u.full_name}</option>)}
              </select>
            </div>
          </div>
          <button type="submit" className="btn-primary w-full" disabled={!valid || createProject.isPending}>
            {createProject.isPending ? <Spinner /> : "Create Project"}
          </button>
        </form>
      </Drawer>
    </div>
  );
}
