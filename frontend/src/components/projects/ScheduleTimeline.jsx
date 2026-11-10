import { useTasks, useMilestones } from "../../api/projects.js";
import { formatDate } from "../../utils/format.js";
import Badge from "../ui/Badge.jsx";
import EmptyState from "../ui/EmptyState.jsx";
import { errorMessage } from "../../lib/apiClient.js";

export default function ScheduleTimeline({ projectId }) {
  const tasks = useTasks(projectId);
  const milestones = useMilestones(projectId);
  if (tasks.isLoading || milestones.isLoading) return <p role="status">Loading schedule...</p>;
  if (tasks.error || milestones.error) return <p role="alert" className="text-rose-600">{errorMessage(tasks.error || milestones.error)}</p>;
  const events = [
    ...(tasks.data?.results || []).map((task) => ({ ...task, key: `task-${task.id}`, kind: "Task", date: task.planned_start || task.planned_end, end: task.planned_end })),
    ...(milestones.data?.results || []).map((milestone) => ({ ...milestone, key: `milestone-${milestone.id}`, kind: "Milestone", date: milestone.due_date })),
  ].sort((a, b) => (a.date || "9999").localeCompare(b.date || "9999"));
  if (!events.length) return <EmptyState title="Your schedule starts here" message="Add tasks and milestones to see the project timeline." />;
  return <div className="card"><h3 className="font-semibold">Project timeline</h3><p className="mt-1 text-sm text-slate-500">Tasks and milestones, ordered by their scheduled date.</p>
    <ol className="ml-2 mt-6 border-l border-slate-200 dark:border-slate-700">{events.map((event) => <li key={event.key} className="relative pb-6 pl-6 last:pb-0">
      <span className={`absolute -left-1.5 top-1.5 h-3 w-3 rounded-full ${event.kind === "Milestone" ? "bg-gold" : "bg-brand"}`} />
      <div className="flex flex-wrap items-start justify-between gap-3"><div><p className="text-xs text-slate-500">{event.kind} · {event.date ? formatDate(event.date) : "Not scheduled"}{event.end && event.end !== event.date ? ` – ${formatDate(event.end)}` : ""}</p><h4 className="mt-1 font-medium">{event.title}</h4></div><Badge status={event.status} label={event.status_display} /></div>
    </li>)}</ol></div>;
}
