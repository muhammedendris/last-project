import { useState } from "react";
import { useWorkers, useCreateWorker, useCreateAssignment, useBulkAttendance } from "../api/workforce.js";
import { useProjects } from "../api/projects.js";
import { useAuth } from "../context/AuthContext.jsx";
import { errorMessage } from "../lib/apiClient.js";
import { hasRole, ROLES } from "../utils/roles.js";
import { formatCurrency } from "../utils/format.js";
import Drawer from "../components/ui/Drawer.jsx";
import EmptyState from "../components/ui/EmptyState.jsx";
import Spinner from "../components/ui/Spinner.jsx";

const WRITE_ROLES = [ROLES.CONTRACTOR_ADMIN, ROLES.CONTRACTOR_PM, ROLES.SITE_ENGINEER];
const today = () => new Date().toISOString().slice(0, 10);
const EMPTY_WORKER = { full_name: "", skill: "", phone: "", daily_rate: "" };
const STATUSES = [
  { value: "present", label: "Present" },
  { value: "late", label: "Late" },
  { value: "absent", label: "Absent" },
];

export default function Workforce() {
  const { user } = useAuth();
  const [tab, setTab] = useState("workers");
  const canWrite = hasRole(user, WRITE_ROLES);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Workforce</h1>
        <p className="text-sm text-slate-500">Manage workers, assignments and daily attendance.</p>
      </div>

      <div className="flex gap-1 border-b border-slate-200 dark:border-slate-700">
        {[["workers", "Workers"], ["attendance", "Attendance"]].map(([key, label]) => (
          <button key={key} onClick={() => setTab(key)}
            className={`-mb-px min-h-11 border-b-2 px-4 py-2 text-sm font-medium transition-colors ${
              tab === key ? "border-brand text-brand" : "border-transparent text-slate-500 hover:text-slate-700"
            }`}>
            {label}
          </button>
        ))}
      </div>

      {tab === "workers" ? <WorkersTab canWrite={canWrite} /> : <AttendanceTab canWrite={canWrite} />}
    </div>
  );
}

function WorkersTab({ canWrite }) {
  const { data, isLoading } = useWorkers();
  const { data: projects } = useProjects();
  const createWorker = useCreateWorker();
  const createAssignment = useCreateAssignment();
  const [addOpen, setAddOpen] = useState(false);
  const [assignFor, setAssignFor] = useState(null);
  const [form, setForm] = useState(EMPTY_WORKER);
  const [assign, setAssign] = useState({ project: "", assigned_date: today() });
  const [error, setError] = useState("");

  const workers = data?.results || [];
  const projectList = projects?.results || [];
  const setF = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));

  async function submitWorker(e) {
    e.preventDefault();
    setError("");
    try {
      await createWorker.mutateAsync({ ...form, daily_rate: form.daily_rate || null });
      setForm(EMPTY_WORKER);
      setAddOpen(false);
    } catch (err) {
      setError(errorMessage(err, "Could not add worker."));
    }
  }

  async function submitAssign(e) {
    e.preventDefault();
    setError("");
    try {
      await createAssignment.mutateAsync({
        worker: assignFor.id,
        project: Number(assign.project),
        assigned_date: assign.assigned_date,
      });
      setAssignFor(null);
      setAssign({ project: "", assigned_date: today() });
    } catch (err) {
      setError(errorMessage(err, "Could not assign worker."));
    }
  }

  return (
    <div className="space-y-4">
      {canWrite && (
        <div className="page-actions sm:justify-end">
          <button className="btn-primary" onClick={() => setAddOpen(true)}>+ New Worker</button>
        </div>
      )}

      {isLoading ? (
        <div className="flex h-40 items-center justify-center text-brand"><Spinner className="h-7 w-7" /></div>
      ) : workers.length === 0 ? (
        <EmptyState title="No workers yet" message="Add workers to your roster to assign them to projects and track attendance." />
      ) : (
        <div className="card table-scroll p-0">
          <table className="min-w-full text-sm">
            <thead className="border-b border-slate-100 text-left text-slate-500 dark:border-slate-700">
              <tr>
                <th className="px-4 py-3">Name</th>
                <th className="px-4 py-3">Skill</th>
                <th className="px-4 py-3">Phone</th>
                <th className="px-4 py-3 text-right">Daily rate</th>
                <th className="px-4 py-3">Status</th>
                {canWrite && <th className="px-4 py-3"></th>}
              </tr>
            </thead>
            <tbody>
              {workers.map((w) => (
                <tr key={w.id} className="border-b border-slate-50 hover:bg-slate-50 dark:border-slate-700/50 dark:hover:bg-slate-700/30">
                  <td className="px-4 py-3 font-medium">{w.full_name}</td>
                  <td className="px-4 py-3 text-slate-500">{w.skill || "—"}</td>
                  <td className="px-4 py-3 text-slate-500">{w.phone || "—"}</td>
                  <td className="px-4 py-3 text-right">{w.daily_rate ? formatCurrency(w.daily_rate) : "—"}</td>
                  <td className="px-4 py-3">
                    <span className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-medium ${
                      w.is_active ? "bg-emerald-100 text-emerald-700" : "bg-slate-100 text-slate-600"
                    }`}>{w.is_active ? "Active" : "Inactive"}</span>
                  </td>
                  {canWrite && (
                    <td className="px-4 py-3 text-right">
                      <button className="text-sm font-medium text-brand hover:underline" onClick={() => setAssignFor(w)}>
                        Assign
                      </button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <Drawer open={addOpen} onClose={() => setAddOpen(false)} title="New Worker">
        {error && <div className="mb-4 rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700">{error}</div>}
        <form onSubmit={submitWorker} className="space-y-4">
          <div><label className="label">Full name *</label>
            <input className="input" required value={form.full_name} onChange={setF("full_name")} /></div>
          <div><label className="label">Skill</label>
            <input className="input" placeholder="Mason, Electrician…" value={form.skill} onChange={setF("skill")} /></div>
          <div><label className="label">Phone</label>
            <input className="input" value={form.phone} onChange={setF("phone")} /></div>
          <div><label className="label">Daily rate (ETB)</label>
            <input className="input" type="number" min="0" step="0.01" value={form.daily_rate} onChange={setF("daily_rate")} /></div>
          <button type="submit" className="btn-primary w-full" disabled={!form.full_name || createWorker.isPending}>
            {createWorker.isPending ? <Spinner /> : "Add Worker"}
          </button>
        </form>
      </Drawer>

      <Drawer open={!!assignFor} onClose={() => setAssignFor(null)} title={`Assign ${assignFor?.full_name || ""}`}>
        {error && <div className="mb-4 rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700">{error}</div>}
        <form onSubmit={submitAssign} className="space-y-4">
          <div>
            <label className="label">Project *</label>
            <select className="input" required value={assign.project}
              onChange={(e) => setAssign((a) => ({ ...a, project: e.target.value }))}>
              <option value="">Select a project…</option>
              {projectList.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
          </div>
          <div>
            <label className="label">Assigned date *</label>
            <input className="input" type="date" required value={assign.assigned_date}
              onChange={(e) => setAssign((a) => ({ ...a, assigned_date: e.target.value }))} />
          </div>
          <button type="submit" className="btn-primary w-full" disabled={!assign.project || createAssignment.isPending}>
            {createAssignment.isPending ? <Spinner /> : "Assign to project"}
          </button>
        </form>
      </Drawer>
    </div>
  );
}

function AttendanceTab({ canWrite }) {
  const { data: workersData } = useWorkers();
  const { data: projects } = useProjects();
  const bulk = useBulkAttendance();
  const [project, setProject] = useState("");
  const [date, setDate] = useState(today());
  const [marks, setMarks] = useState({});
  const [error, setError] = useState("");
  const [done, setDone] = useState(false);

  const workers = (workersData?.results || []).filter((w) => w.is_active);
  const projectList = projects?.results || [];

  async function submit(e) {
    e.preventDefault();
    setError("");
    setDone(false);
    try {
      const entries = workers.map((w) => ({ worker: w.id, status: marks[w.id] || "present" }));
      await bulk.mutateAsync({ project: Number(project), date, entries });
      setDone(true);
    } catch (err) {
      setError(errorMessage(err, "Could not submit attendance."));
    }
  }

  if (!canWrite) {
    return <EmptyState title="Read-only" message="Your role cannot record attendance." />;
  }

  return (
    <form onSubmit={submit} className="card space-y-4">
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <div>
          <label className="label">Project *</label>
          <select className="input" required value={project} onChange={(e) => setProject(e.target.value)}>
            <option value="">Select a project…</option>
            {projectList.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
          </select>
        </div>
        <div>
          <label className="label">Date *</label>
          <input className="input" type="date" required value={date} onChange={(e) => setDate(e.target.value)} />
        </div>
      </div>

      {error && <div className="rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700">{error}</div>}
      {done && <div className="rounded-lg bg-emerald-50 px-3 py-2 text-sm text-emerald-700">Attendance recorded.</div>}

      {workers.length === 0 ? (
        <EmptyState title="No active workers" message="Add workers first to record attendance." />
      ) : (
        <div className="divide-y divide-slate-100 dark:divide-slate-700">
          {workers.map((w) => (
            <div key={w.id} className="flex flex-col gap-2 py-3 sm:flex-row sm:items-center sm:justify-between sm:gap-3">
              <span className="text-sm font-medium">{w.full_name}</span>
              <div className="flex flex-wrap gap-1">
                {STATUSES.map((s) => {
                  const active = (marks[w.id] || "present") === s.value;
                  return (
                    <button key={s.value} type="button"
                      onClick={() => setMarks((m) => ({ ...m, [w.id]: s.value }))}
                      className={`min-h-11 rounded-lg px-2.5 py-1 text-xs font-medium transition-colors ${
                        active ? "bg-brand text-white" : "bg-slate-100 text-slate-600 hover:bg-slate-200 dark:bg-slate-700 dark:text-slate-300"
                      }`}>
                      {s.label}
                    </button>
                  );
                })}
              </div>
            </div>
          ))}
        </div>
      )}

      <button type="submit" className="btn-primary w-full" disabled={!project || workers.length === 0 || bulk.isPending}>
        {bulk.isPending ? <Spinner /> : "Submit attendance"}
      </button>
    </form>
  );
}
