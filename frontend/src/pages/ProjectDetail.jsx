import { useState } from "react";
import { useParams, Link, useSearchParams } from "react-router-dom";
import {
  useProject,
  useProjectTransition,
  useTasks,
  useCreateTask,
  useTaskTransition,
  useMilestones,
  useCreateMilestone,
  useUpdateMilestone,
  useProgressUpdates,
  useRecordProgress,
  useUpdateTask,
} from "../api/projects.js";
import { useExpenses } from "../api/budget.js";
import { useUsers } from "../api/users.js";
import { useAssignments } from "../api/workforce.js";
import ProjectEditDrawer from "../components/projects/ProjectEditDrawer.jsx";
import ScheduleTimeline from "../components/projects/ScheduleTimeline.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { hasRole, ROLES } from "../utils/roles.js";
import { errorMessage } from "../lib/apiClient.js";
import Badge from "../components/ui/Badge.jsx";
import Icon from "../components/ui/Icon.jsx";
import Spinner from "../components/ui/Spinner.jsx";
import Drawer from "../components/ui/Drawer.jsx";
import EmptyState from "../components/ui/EmptyState.jsx";
import AssignConsultantModal from "../components/projects/AssignConsultantModal.jsx";
import { formatCurrency, formatDate } from "../utils/format.js";

const STATUS_LABELS = {
  created: "Created", planned: "Planned", in_progress: "In Progress", on_hold: "On Hold",
  completed: "Completed", closed: "Closed", cancelled: "Cancelled",
  pending: "Pending", assigned: "Assigned", review: "Review",
  approaching: "Approaching", missed: "Missed",
};
// Legal next states, mirroring backend constants.py (client-side for good UX;
// the server still enforces them).
const PROJECT_NEXT = {
  created: ["planned", "cancelled"], planned: ["in_progress", "cancelled"],
  in_progress: ["on_hold", "completed"], on_hold: ["in_progress", "cancelled"],
  completed: ["closed"], closed: [], cancelled: [],
};
const TASK_NEXT = {
  pending: ["assigned", "cancelled"], assigned: ["in_progress", "cancelled"],
  in_progress: ["review"], review: ["completed", "in_progress"], completed: [], cancelled: [],
};
const MILESTONE_STATUSES = ["pending", "approaching", "completed", "missed"];
const PROJECT_WRITE = [ROLES.CLIENT_ADMIN, ROLES.CONTRACTOR_ADMIN, ROLES.CONTRACTOR_PM];
const TASK_WRITE = [...PROJECT_WRITE, ROLES.SITE_ENGINEER];
// Site logs / progress updates are the Site Engineer's alone (FREQ-11) —
// mirrors SITE_LOG_ROLES in apps/projects/views.py.
const SITE_LOG_WRITE = [ROLES.SITE_ENGINEER];
// Appointing the supervising consultant is the owning Client's call — mirrors
// CONSULTANT_ASSIGN_ROLES in apps/projects/views.py.
const CONSULTANT_ASSIGN = [ROLES.CLIENT_ADMIN, ROLES.PROCUREMENT_MANAGER];
const CONSULTANT_PROJECT_STATUSES = ["created", "planned", "in_progress", "on_hold"];
const TABS = ["overview", "tasks", "milestones", "schedule", "progress"];

function Stat({ label, value }) {
  return (
    <div className="card">
      <div className="text-sm text-slate-500 dark:text-slate-400">{label}</div>
      <div className="mt-1 text-lg font-semibold">{value}</div>
    </div>
  );
}

function transitionBtnClass(status) {
  return status === "cancelled"
    ? "rounded-lg border border-rose-200 px-3 py-1.5 text-sm font-medium text-rose-600 hover:bg-rose-50 dark:border-rose-900 dark:hover:bg-rose-950/40"
    : "rounded-lg border border-slate-200 px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-700";
}

export default function ProjectDetail() {
  const { id } = useParams();
  const { user } = useAuth();
  const { data: project, isLoading, error: loadError } = useProject(id);
  const transition = useProjectTransition(id);
  const [params, setParams] = useSearchParams();
  const tab = TABS.includes(params.get("tab")) ? params.get("tab") : "overview";
  const setTab = (tab) => setParams({ tab });
  const [editing, setEditing] = useState(false);
  const [err, setErr] = useState("");

  if (loadError) return <p role="alert" className="text-rose-600">{errorMessage(loadError)}</p>;
  if (isLoading || !project) {
    return (
      <div className="flex h-64 items-center justify-center text-brand">
        <Spinner className="h-8 w-8" />
      </div>
    );
  }

  const canProject = hasRole(user, PROJECT_WRITE);
  const canTask = hasRole(user, TASK_WRITE);
  const canSiteLog = hasRole(user, SITE_LOG_WRITE);
  const nextStates = PROJECT_NEXT[project.status] || [];

  async function doTransition(status) {
    setErr("");
    try {
      await transition.mutateAsync(status);
    } catch (e) {
      setErr(errorMessage(e, "Could not change status."));
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <Link to="/projects" className="inline-flex items-center gap-1 text-sm text-brand hover:underline"><Icon name="arrowLeft" className="h-4 w-4 shrink-0" />Back to projects</Link>
        <div className="mt-2 flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="text-2xl font-semibold">{project.name}</h1>
            <Badge status={project.status} label={project.status_display} />
            <span className="font-mono text-xs text-slate-400">{project.code}</span>
          </div>
          {canProject && nextStates.length > 0 && (
            <div className="flex flex-wrap gap-2">
              {nextStates.map((s) => (
                <button key={s} onClick={() => doTransition(s)} disabled={transition.isPending}
                  className={`inline-flex items-center gap-1 ${transitionBtnClass(s)}`}>
                  <Icon name="arrowRight" className="h-4 w-4 shrink-0" /> {STATUS_LABELS[s]}
                </button>
              ))}
            </div>
          )}
          {canProject && <button className="btn-ghost" onClick={() => setEditing(true)}>Edit project</button>}
          <Link className="btn-ghost" to={`/recommendations?project=${id}`}>Recommendations</Link>
        </div>
        {project.location && <p className="text-sm text-slate-500 dark:text-slate-400">{project.location}</p>}
        {err && <div className="mt-2 rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700 dark:bg-rose-950/40 dark:text-rose-300">{err}</div>}
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Stat label="Progress" value={`${project.progress_percent}%`} />
        <Stat label="Budget" value={project.budget_total ? formatCurrency(project.budget_total) : "—"} />
        <Stat label="Start" value={formatDate(project.start_date)} />
        <Stat label="End" value={formatDate(project.end_date)} />
      </div>

      {/* Tabs */}
      <div className="flex gap-1 overflow-x-auto overscroll-x-contain border-b border-slate-200 dark:border-slate-700">
        {TABS.map((t) => (
          <button key={t} onClick={() => setTab(t)}
            className={`min-h-11 shrink-0 px-4 py-2 text-sm font-medium capitalize transition-colors ${
              tab === t
                ? "border-b-2 border-brand text-brand dark:text-gold dark:border-gold"
                : "text-slate-500 hover:text-brand dark:text-slate-400"
            }`}>
            {t}
          </button>
        ))}
      </div>

      {tab === "overview" && <OverviewTab project={project} id={id} user={user} />}
      {tab === "tasks" && <TasksTab id={id} canTask={canTask} />}
      {tab === "milestones" && <MilestonesTab id={id} canWrite={canProject} />}
      {tab === "progress" && <ProgressTab id={id} canWrite={canSiteLog} />}
      {tab === "schedule" && <ScheduleTimeline projectId={id} />}
      {editing && <ProjectEditDrawer project={project} onClose={() => setEditing(false)} />}
    </div>
  );
}

function OverviewTab({ project, id, user }) {
  const { data: expenses } = useExpenses({ project: id });
  const [assignOpen, setAssignOpen] = useState(false);
  const stakeholders = [
    ["Manager", project.manager_name],
    ["Site engineer", project.site_engineer_name],
    ["Contractor", project.contractor_tenant_name],
    ["Consultant", project.consultant_tenant_name],
  ];
  // Only the *owning* Client appoints the consultant — the same rule the
  // server enforces in services.assign_consultant(). Contractor and consultant
  // tenants can see this project too, so role alone is not enough.
  const ownsProject = !!user?.tenant && user.tenant === project.tenant;
  const canAssignConsultant =
    ownsProject && hasRole(user, CONSULTANT_ASSIGN)
    && CONSULTANT_PROJECT_STATUSES.includes(project.status);

  return (
    <div className="space-y-6">
      {project.description && (
        <div className="card">
          <h3 className="mb-2 font-semibold">Description</h3>
          <p className="text-sm text-slate-600 dark:text-slate-300">{project.description}</p>
        </div>
      )}

      <div className="card">
        <div className="page-header mb-3">
          <h3 className="font-semibold">Stakeholders</h3>
          {canAssignConsultant && (
            <button
              onClick={() => setAssignOpen(true)}
              className="rounded-lg border border-slate-200 px-3 py-1.5 text-sm font-medium
                         text-slate-700 hover:bg-slate-50 dark:border-slate-700
                         dark:text-slate-200 dark:hover:bg-slate-700"
            >
              {project.consultant_tenant ? "Change consultant" : "+ Assign consultant"}
            </button>
          )}
        </div>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {stakeholders.map(([label, value]) => (
            <div key={label}>
              <div className="text-xs text-slate-400">{label}</div>
              <div className="text-sm font-medium">{value || "—"}</div>
            </div>
          ))}
        </div>
      </div>

      {/* Mounted only while open so the form always initialises from the
          current assignment, and so the consultant directory isn't fetched on
          every visit to a project page. */}
      {canAssignConsultant && assignOpen && (
        <AssignConsultantModal
          open
          onClose={() => setAssignOpen(false)}
          project={project}
          projectId={id}
        />
      )}

      <div className="card table-scroll p-0">
        <h3 className="px-4 pt-4 font-semibold">Recent expenses</h3>
        <table className="mt-3 min-w-full text-sm">
          <thead className="border-b border-slate-100 text-left text-slate-500 dark:border-slate-700">
            <tr>
              <th className="px-4 py-2">Date</th>
              <th className="px-4 py-2">Category</th>
              <th className="px-4 py-2">Description</th>
              <th className="px-4 py-2 text-right">Amount</th>
            </tr>
          </thead>
          <tbody>
            {(expenses?.results || []).map((e) => (
              <tr key={e.id} className="border-b border-slate-50 dark:border-slate-700/50">
                <td className="px-4 py-2 text-slate-500">{formatDate(e.expense_date)}</td>
                <td className="px-4 py-2">{e.category_name || "—"}</td>
                <td className="px-4 py-2">{e.description || "—"}</td>
                <td className="px-4 py-2 text-right font-medium">{formatCurrency(e.amount)}</td>
              </tr>
            ))}
            {(!expenses?.results || expenses.results.length === 0) && (
              <tr><td colSpan={4} className="px-4 py-6 text-center text-slate-400">No expenses yet.</td></tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function TasksTab({ id, canTask }) {
  const { data, isLoading } = useTasks(id);
  const { data: usersData } = useUsers();
  const createTask = useCreateTask(id);
  const editTask = useUpdateTask(id);
  const { data: assignments } = useAssignments({ project: id, is_active: true });
  const [editing, setEditing] = useState(null);
  const transition = useTaskTransition(id);
  const [open, setOpen] = useState(false);
  const blank = { title: "", description: "", assignee: "", planned_start: "", planned_end: "", workers: [], completion_percent: 0 };
  const [form, setForm] = useState(blank);
  const [err, setErr] = useState("");
  const update = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));
  const tasks = data?.results || [];
  const users = usersData?.results || [];

  async function onSubmit(e) {
    e.preventDefault();
    setErr("");
    try {
      const payload = {
        project: id,
        title: form.title,
        description: form.description,
        assignee: form.assignee || null,
        planned_start: form.planned_start || null,
        planned_end: form.planned_end || null,
        workers: form.workers, completion_percent: Number(form.completion_percent),
      };
      if (editing) await editTask.mutateAsync({ ...payload, id: editing.id, row_version: editing.row_version });
      else await createTask.mutateAsync(payload);
      setForm(blank); setEditing(null);
      setOpen(false);
    } catch (e2) {
      setErr(errorMessage(e2, "Could not create task."));
    }
  }

  return (
    <div className="space-y-4">
      <div className="page-header">
        <h3 className="font-semibold">Tasks</h3>
        {canTask && <button className="btn-primary" onClick={() => { setForm(blank); setEditing(null); setOpen(true); }}>+ Add task</button>}
      </div>

      {isLoading ? (
        <div className="flex h-32 items-center justify-center text-brand"><Spinner /></div>
      ) : tasks.length === 0 ? (
        <EmptyState title="No tasks yet" message="Break this project down into assignable tasks." />
      ) : (
        <div className="card table-scroll p-0">
          <table className="min-w-full text-sm">
            <thead className="border-b border-slate-100 text-left text-slate-500 dark:border-slate-700">
              <tr>
                <th className="px-4 py-2">Task</th>
                <th className="px-4 py-2">Assignee</th>
                <th className="px-4 py-2">Status</th>
                <th className="px-4 py-2">Actions</th>
              </tr>
            </thead>
            <tbody>
              {tasks.map((t) => (
                <tr key={t.id} className="border-b border-slate-50 align-top dark:border-slate-700/50">
                  <td className="px-4 py-3 font-medium">{t.title}</td>
                  <td className="px-4 py-3 text-slate-500">{t.assignee_name || "—"}<p className="mt-1 text-xs">{(t.worker_names || []).join(", ")}</p></td>
                  <td className="px-4 py-3"><Badge status={t.status} label={t.status_display} /></td>
                  <td className="px-4 py-3">
                    {canTask ? (
                      <div className="flex flex-wrap gap-1.5">
                        <button className="text-xs font-medium text-brand" onClick={() => { setEditing(t); setForm({ ...blank, ...t, assignee: t.assignee || "", planned_start: t.planned_start || "", planned_end: t.planned_end || "" }); setOpen(true); }}>Edit</button>
                        {(TASK_NEXT[t.status] || []).map((s) => (
                          <button key={s} onClick={() => transition.mutate({ id: t.id, status: s })}
                            className="inline-flex items-center gap-1 rounded-md border border-slate-200 px-2 py-1 text-xs font-medium hover:bg-slate-50 dark:border-slate-700 dark:hover:bg-slate-700">
                            <Icon name="arrowRight" className="h-3.5 w-3.5 shrink-0" /> {STATUS_LABELS[s]}
                          </button>
                        ))}
                        {(TASK_NEXT[t.status] || []).length === 0 && <span className="text-xs text-slate-400">—</span>}
                      </div>
                    ) : <span className="text-xs text-slate-400">—</span>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {transition.error && <p role="alert" className="text-sm text-rose-600">{errorMessage(transition.error)}</p>}
      <Drawer open={open} onClose={() => setOpen(false)} title={editing ? "Edit task" : "New task"}>
        {err && <div className="mb-4 rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700">{err}</div>}
        <form onSubmit={onSubmit} className="space-y-4">
          <div>
            <label className="label">Title *</label>
            <input className="input" required value={form.title} onChange={update("title")} />
          </div>
          <div>
            <label className="label">Description</label>
            <textarea className="input" rows={3} value={form.description} onChange={update("description")} />
          </div>
          <div>
            <label className="label">Assignee</label>
            <select className="input" value={form.assignee} onChange={update("assignee")}>
              <option value="">Unassigned</option>
              {users.map((u) => <option key={u.id} value={u.id}>{u.full_name}</option>)}
            </select>
          </div>
          <div className="form-grid">
            <div>
              <label className="label">Planned start</label>
              <input className="input" type="date" value={form.planned_start} onChange={update("planned_start")} />
            </div>
            <div>
              <label className="label">Planned end</label>
              <input className="input" type="date" value={form.planned_end} onChange={update("planned_end")} />
            </div>
          </div>
          <label className="block"><span className="label">Completion (%)</span><input className="input" type="number" min="0" max="100" value={form.completion_percent} onChange={update("completion_percent")} /></label>
          <fieldset><legend className="label">Assigned workers</legend><p className="mb-2 text-xs text-slate-500">Assign workers to the project in Workforce first.</p>{(assignments?.results || []).map((assignment) => <label key={assignment.id} className="flex min-h-10 items-center gap-2 text-sm"><input type="checkbox" checked={form.workers.includes(assignment.worker)} onChange={(e) => setForm((f) => ({ ...f, workers: e.target.checked ? [...f.workers, assignment.worker] : f.workers.filter((worker) => worker !== assignment.worker) }))} />{assignment.worker_name}</label>)}</fieldset>
          <button type="submit" className="btn-primary w-full" disabled={!form.title || createTask.isPending || editTask.isPending}>
            {createTask.isPending || editTask.isPending ? <Spinner /> : editing ? "Save task" : "Add task"}
          </button>
        </form>
      </Drawer>
    </div>
  );
}

function MilestonesTab({ id, canWrite }) {
  const { data, isLoading } = useMilestones(id);
  const createMilestone = useCreateMilestone(id);
  const updateMilestone = useUpdateMilestone(id);
  const [editing, setEditing] = useState(null);
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({ title: "", due_date: "" });
  const [err, setErr] = useState("");
  const update = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));
  const milestones = data?.results || [];

  async function onSubmit(e) {
    e.preventDefault();
    setErr("");
    try {
      if (editing) await updateMilestone.mutateAsync({ id: editing.id, ...form });
      else await createMilestone.mutateAsync({ project: id, title: form.title, due_date: form.due_date });
      setForm({ title: "", due_date: "" });
      setOpen(false);
    } catch (e2) {
      setErr(errorMessage(e2, "Could not create milestone."));
    }
  }

  function changeStatus(m, status) {
    const payload = { id: m.id, status };
    if (status === "completed") payload.completed_at = new Date().toISOString().slice(0, 10);
    updateMilestone.mutate(payload);
  }

  return (
    <div className="space-y-4">
      <div className="page-header">
        <h3 className="font-semibold">Milestones</h3>
        {canWrite && <button className="btn-primary" onClick={() => { setEditing(null); setForm({ title: "", due_date: "" }); setOpen(true); }}>+ Add milestone</button>}
      </div>

      {isLoading ? (
        <div className="flex h-32 items-center justify-center text-brand"><Spinner /></div>
      ) : milestones.length === 0 ? (
        <EmptyState title="No milestones yet" message="Add key dates to track this project's schedule." />
      ) : (
        <div className="card table-scroll p-0">
          <table className="min-w-full text-sm">
            <thead className="border-b border-slate-100 text-left text-slate-500 dark:border-slate-700">
              <tr>
                <th className="px-4 py-2">Milestone</th>
                <th className="px-4 py-2">Due</th>
                <th className="px-4 py-2">Status</th>
              </tr>
            </thead>
            <tbody>
              {milestones.map((m) => (
                <tr key={m.id} className="border-b border-slate-50 dark:border-slate-700/50">
                  <td className="px-4 py-3 font-medium">{m.title}{canWrite && <button className="ml-3 text-xs text-brand" onClick={() => { setEditing(m); setForm({ title: m.title, due_date: m.due_date }); setOpen(true); }}>Edit</button>}</td>
                  <td className="px-4 py-3 text-slate-500">{formatDate(m.due_date)}</td>
                  <td className="px-4 py-3">
                    {canWrite ? (
                      <select value={m.status} onChange={(e) => changeStatus(m, e.target.value)}
                        className="rounded-md border border-slate-200 bg-white px-2 py-1 text-xs dark:border-slate-700 dark:bg-slate-700">
                        {MILESTONE_STATUSES.map((s) => <option key={s} value={s}>{STATUS_LABELS[s]}</option>)}
                      </select>
                    ) : <Badge status={m.status} label={m.status_display} />}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {updateMilestone.error && <p role="alert" className="text-sm text-rose-600">{errorMessage(updateMilestone.error)}</p>}
      <Drawer open={open} onClose={() => setOpen(false)} title={editing ? "Edit milestone" : "New milestone"}>
        {err && <div className="mb-4 rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700">{err}</div>}
        <form onSubmit={onSubmit} className="space-y-4">
          <div>
            <label className="label">Title *</label>
            <input className="input" required value={form.title} onChange={update("title")} />
          </div>
          <div>
            <label className="label">Due date *</label>
            <input className="input" type="date" required value={form.due_date} onChange={update("due_date")} />
          </div>
          <button type="submit" className="btn-primary w-full" disabled={!form.title || !form.due_date || createMilestone.isPending}>
            {createMilestone.isPending || updateMilestone.isPending ? <Spinner /> : editing ? "Save milestone" : "Add milestone"}
          </button>
        </form>
      </Drawer>
    </div>
  );
}

function ProgressTab({ id, canWrite }) {
  const { data, isLoading } = useProgressUpdates(id);
  const record = useRecordProgress(id);
  const [form, setForm] = useState({ percent_complete: "", narrative: "", report_date: new Date().toISOString().slice(0, 10) });
  const [err, setErr] = useState("");
  const update = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));
  const updates = data?.results || [];

  async function onSubmit(e) {
    e.preventDefault();
    setErr("");
    try {
      await record.mutateAsync({
        percent_complete: Number(form.percent_complete),
        narrative: form.narrative,
        report_date: form.report_date,
      });
      setForm((f) => ({ ...f, percent_complete: "", narrative: "" }));
    } catch (e2) {
      setErr(errorMessage(e2, "Could not record progress."));
    }
  }

  return (
    <div className="space-y-4">
      {canWrite && (
        <form onSubmit={onSubmit} className="card space-y-3">
          <h3 className="font-semibold">Record progress</h3>
          <label className="block"><span className="label">Report date</span><input className="input max-w-xs" type="date" required max={new Date().toISOString().slice(0, 10)} value={form.report_date} onChange={update("report_date")} /></label>
          {err && <div className="rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700">{err}</div>}
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <div>
              <label className="label">% complete *</label>
              <input className="input" type="number" min="0" max="100" step="0.01" required
                value={form.percent_complete} onChange={update("percent_complete")} />
            </div>
            <div className="sm:col-span-3">
              <label className="label">Narrative</label>
              <input className="input" value={form.narrative} onChange={update("narrative")}
                placeholder="What was achieved in this period?" />
            </div>
          </div>
          <button type="submit" className="btn-primary" disabled={form.percent_complete === "" || record.isPending}>
            {record.isPending ? <Spinner /> : "Record"}
          </button>
        </form>
      )}

      {isLoading ? (
        <div className="flex h-32 items-center justify-center text-brand"><Spinner /></div>
      ) : updates.length === 0 ? (
        <EmptyState title="No progress updates yet" message="Log progress to build a project timeline." />
      ) : (
        <div className="space-y-3">
          {updates.map((u) => (
            <div key={u.id} className="card">
              <div className="page-header">
                <span className="font-semibold text-brand dark:text-gold">{u.percent_complete}%</span>
                <span className="text-xs text-slate-400">{formatDate(u.report_date)} · {u.reported_by_name || "—"}</span>
              </div>
              {u.narrative && <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">{u.narrative}</p>}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
