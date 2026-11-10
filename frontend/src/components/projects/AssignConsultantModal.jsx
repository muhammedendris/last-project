import { useMemo, useState } from "react";
import { useAssignConsultant, useProjects } from "../../api/projects.js";
import { useAuth } from "../../context/AuthContext.jsx";
import { errorMessage } from "../../lib/apiClient.js";
import ConsultantDirectory from "../consultants/ConsultantDirectory.jsx";
import Drawer from "../ui/Drawer.jsx";
import Spinner from "../ui/Spinner.jsx";

const ACTIVE_PROJECT_STATUSES = new Set(["created", "planned", "in_progress", "on_hold"]);

export default function AssignConsultantModal({
  open,
  onClose,
  project = null,
  projectId = null,
  consultant = null,
}) {
  const { user } = useAuth();
  const { data: projectsData, isLoading: projectsLoading } = useProjects({
    page_size: 100,
    ordering: "name",
  });
  const [selectedProjectId, setSelectedProjectId] = useState(projectId ?? project?.id ?? "");
  const [selectedTenantId, setSelectedTenantId] = useState(
    consultant?.tenant_id ?? project?.consultant_tenant ?? "",
  );
  const [err, setErr] = useState("");
  const assign = useAssignConsultant(selectedProjectId);

  const activeProjects = useMemo(() => {
    const rows = Array.isArray(projectsData) ? projectsData : projectsData?.results || [];
    return rows.filter((row) =>
      row.tenant === user?.tenant && ACTIVE_PROJECT_STATUSES.has(row.status),
    );
  }, [projectsData, user?.tenant]);

  const selectedProject = project || activeProjects.find(
    (row) => String(row.id) === String(selectedProjectId),
  );
  const currentTenantId = selectedProject?.consultant_tenant ?? "";
  const unchanged = String(currentTenantId) === String(selectedTenantId);
  const canSubmit = selectedProjectId !== "" && (selectedTenantId !== "" || !!project) && !unchanged;

  async function onSubmit(event) {
    event.preventDefault();
    setErr("");
    try {
      await assign.mutateAsync(selectedTenantId === "" ? null : Number(selectedTenantId));
      onClose();
    } catch (requestError) {
      setErr(errorMessage(requestError, "Could not assign the consultant."));
    }
  }

  return (
    <Drawer open={open} onClose={onClose} title="Assign consultant" size={consultant ? "lg" : "xl"}>
      {err && (
        <div className="mb-4 rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700 dark:bg-rose-950/40 dark:text-rose-300">
          {err}
        </div>
      )}
      <form onSubmit={onSubmit} className="space-y-5">
        <p className="text-sm text-slate-500 dark:text-slate-400">
          Choose an active project and a consultant. Once assigned, the consultant organisation can access that project.
        </p>

        {!project && (
          <div>
            <label className="label" htmlFor="consultant-project">Active project</label>
            {projectsLoading ? (
              <div className="flex h-11 items-center text-brand"><Spinner /></div>
            ) : (
              <select id="consultant-project" className="input" value={selectedProjectId}
                onChange={(event) => setSelectedProjectId(event.target.value)} required>
                <option value="">Select an active project…</option>
                {activeProjects.map((row) => (
                  <option key={row.id} value={row.id}>{row.name} · {row.status_display}</option>
                ))}
              </select>
            )}
            {!projectsLoading && activeProjects.length === 0 && (
              <p className="mt-1 text-xs text-slate-400">No active client-owned projects are available.</p>
            )}
          </div>
        )}

        {project && (
          <div className="rounded-lg border border-slate-200 bg-slate-50 px-4 py-3 dark:border-slate-700 dark:bg-slate-900/40">
            <div className="text-xs uppercase tracking-wide text-slate-400">Project</div>
            <div className="mt-1 font-medium">{project.name}</div>
            <div className="text-sm text-slate-500">{project.status_display}</div>
          </div>
        )}

        {consultant ? (
          <div className="rounded-xl border border-brand/30 bg-brand-50/60 p-4 dark:bg-brand/10">
            <div className="text-xs uppercase tracking-wide text-brand">Selected consultant</div>
            <h3 className="mt-1 font-semibold">{consultant.name}</h3>
            <p className="text-sm text-slate-600 dark:text-slate-300">
              {consultant.specialization || "General construction consultancy"} · {consultant.years_of_experience} years experience
            </p>
          </div>
        ) : (
          <ConsultantDirectory compact selectedTenantId={selectedTenantId}
            onSelect={(profile) => setSelectedTenantId(profile.tenant_id)}
            actionLabel="Select consultant" />
        )}

        {project?.consultant_tenant_name && (
          <p className="text-xs text-slate-400">Currently assigned: {project.consultant_tenant_name}</p>
        )}

        <div className="sticky bottom-0 flex gap-2 border-t border-slate-100 bg-white pt-4 dark:border-slate-700 dark:bg-slate-800">
          <button type="submit" className="btn-primary flex-1" disabled={!canSubmit || assign.isPending}>
            {assign.isPending ? <Spinner /> : "Confirm assignment"}
          </button>
          {project?.consultant_tenant && (
            <button type="button" className="btn-ghost" onClick={() => setSelectedTenantId("")}
              disabled={assign.isPending}>Unassign</button>
          )}
          <button type="button" onClick={onClose} className="btn-ghost">Cancel</button>
        </div>
      </form>
    </Drawer>
  );
}
