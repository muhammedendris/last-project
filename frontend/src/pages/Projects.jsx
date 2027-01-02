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
import Icon from "../components/ui/Icon.jsx";

const WRITE_ROLES = [ROLES.CLIENT_ADMIN, ROLES.CONTRACTOR_ADMIN, ROLES.CONTRACTOR_PM];
const EMPTY = { name: "", description: "", location: "", start_date: "", end_date: "", budget_total: "", manager: "", site_engineer: "" };

export default function Projects() {
  const { user } = useAuth();
  const [search, setSearch] = useState("");
  const [searchQuery, setSearchQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [page, setPage] = useState(1);
  const { data, isLoading, isError, refetch } = useProjects({ search: searchQuery || undefined, status: statusFilter || undefined, page });
  useEffect(() => {
    const timer = setTimeout(() => { setSearchQuery(search); setPage(1); }, 300);
    return () => clearTimeout(timer);
  }, [search]);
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
      <div className="page-header">
        <div>
          <h1 className="text-2xl font-semibold">Projects</h1>
          <p className="text-sm text-slate-500">Manage delivery, track progress and keep every project moving.</p>
        </div>
        {canCreate && (
          <button className="btn-primary" onClick={() => setOpen(true)}><Icon name="plus" className="h-4 w-4" /> New Project</button>
        )}
      </div>

      <div className="flex flex-col gap-3 sm:flex-row sm:flex-wrap sm:items-center">
        <div className="relative w-full sm:max-w-sm">
          <span className="pointer-events-none absolute inset-y-0 left-3.5 flex items-center text-slate-400"><Icon name="search" className="h-4 w-4" /></span>
          <input className="input pl-10" aria-label="Search projects" placeholder="Search by name, code or location..." value={search} onChange={(event) => setSearch(event.target.value)} />
        </div>
        <select className="input sm:w-44" aria-label="Filter projects by status" value={statusFilter} onChange={(event) => { setStatusFilter(event.target.value); setPage(1); }}>
          <option value="">All statuses</option>
          <option value="created">Created</option>
          <option value="planned">Planned</option>
          <option value="in_progress">In progress</option>
          <option value="on_hold">On hold</option>
          <option value="completed">Completed</option>
          <option value="closed">Closed</option>
          <option value="cancelled">Cancelled</option>
        </select>
        <span className="text-xs text-slate-500 sm:ml-auto" aria-live="polite">{isLoading ? "Loading projects..." : `${data?.count ?? 0} project${data?.count === 1 ? "" : "s"}`}</span>
      </div>

      {isError ? (
        <EmptyState title="Projects could not be loaded" message="Please try again to load your project portfolio." action={<button className="btn-primary mt-2" onClick={() => refetch()}>Try again</button>} />
      ) : isLoading ? (
        <div className="flex h-48 items-center justify-center text-brand">
          <Spinner className="h-7 w-7" />
        </div>
      ) : results.length === 0 ? (
        <EmptyState title={searchQuery || statusFilter ? "No matching projects" : "No projects yet"}
          message={searchQuery || statusFilter ? "Try another search or clear the status filter." : "Create your first construction project to start tracking progress, budget and workforce."} />
      ) : (
        <div className="card table-scroll p-0">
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
                    <Link to={`/projects/${p.id}`} className="text-slate-800 hover:text-brand dark:text-slate-100 dark:hover:text-blue-300">{p.name}</Link>
                    {p.location && <div className="mt-1 text-[11px] font-normal text-slate-400">{p.location}</div>}
                  </td>
                  <td className="px-4 py-3"><Badge status={p.status} label={p.status_display} /></td>
                  <td className="px-4 py-3">
                    <div className="flex min-w-28 items-center gap-3">
                      <div className="h-1.5 w-16 overflow-hidden rounded-full bg-slate-100 dark:bg-slate-700" aria-hidden="true"><div className="h-full rounded-full bg-brand dark:bg-blue-400" style={{ width: `${Math.min(100, Math.max(0, Number(p.progress_percent)))}%` }} /></div>
                      <span className="text-xs tabular-nums">{p.progress_percent}%</span>
                    </div>
                  </td>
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
      {(data?.next || data?.previous) && (
        <div className="flex items-center justify-between gap-3">
          <span className="text-xs text-slate-500">Page {page}</span>
          <div className="flex gap-2">
            <button className="btn-ghost" disabled={!data.previous || isLoading} onClick={() => setPage((current) => current - 1)}>Previous</button>
            <button className="btn-ghost" disabled={!data.next || isLoading} onClick={() => setPage((current) => current + 1)}>Next</button>
          </div>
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
          <div className="form-grid">
            <div>
              <label className="label">Start date *</label>
              <input className="input" type="date" required value={form.start_date} onChange={update("start_date")} />
            </div>
            <div>
              <label className="label">End date *</label>
              <input className="input" type="date" required value={form.end_date} onChange={update("end_date")} />
            </div>
          </div>
          <div className="form-grid">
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
          <div>
            <label className="label">Total budget (ETB)</label>
            <input className="input" type="number" min="0" step="0.01"
              value={form.budget_total} onChange={update("budget_total")} />
          </div>
          {/* Reference-budget card from the recommendation engine, surfaced as
              the budget is entered (SRS §4.10 line 1027). */}
          {budgetRef?.result && <RecommendationCard rec={budgetRef.result} />}
          <button type="submit" className="btn-primary w-full" disabled={!valid || createProject.isPending}>
            {createProject.isPending ? <Spinner /> : "Create Project"}
          </button>
        </form>
      </Drawer>
    </div>
  );
}
