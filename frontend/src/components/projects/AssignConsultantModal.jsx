import { useState } from "react";
import { useConsultants } from "../../api/consultants.js";
import { useAssignConsultant } from "../../api/projects.js";
import { errorMessage } from "../../lib/apiClient.js";
import Drawer from "../ui/Drawer.jsx";
import Spinner from "../ui/Spinner.jsx";

// Appoint the Consultant organisation that supervises a project (SRS §3.5).
//
// The Client and the Consultant registered on the platform independently, so
// the dropdown is fed by the cross-tenant directory at GET /consultants/ rather
// than by the caller's own user list. Eligibility (active, not the owner or the
// contractor) is decided server-side in projects.services.assign_consultant —
// this form only has to surface the resulting message.
//
// `projectId` is passed separately from `project` on purpose: it must be the
// *same* value ProjectDetail feeds useProject(), because that is what the
// invalidation after a successful save is keyed on. Using `project.id` here
// instead would key on a number against the route param's string and silently
// leave the page showing a stale consultant.
export default function AssignConsultantModal({ open, onClose, project, projectId }) {
  const { data, isLoading } = useConsultants({ page_size: 100 });
  const assign = useAssignConsultant(projectId);
  const [selected, setSelected] = useState(project.consultant_tenant ?? "");
  const [err, setErr] = useState("");
  const consultants = data?.results || [];

  async function onSubmit(e) {
    e.preventDefault();
    setErr("");
    try {
      await assign.mutateAsync(selected === "" ? null : Number(selected));
      onClose();
    } catch (e2) {
      setErr(errorMessage(e2, "Could not assign the consultant."));
    }
  }

  return (
    <Drawer open={open} onClose={onClose} title="Assign consultant">
      {err && (
        <div className="mb-4 rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700
                        dark:bg-rose-950/40 dark:text-rose-300">
          {err}
        </div>
      )}
      <form onSubmit={onSubmit} className="space-y-4">
        <p className="text-sm text-slate-500 dark:text-slate-400">
          Appoint a registered consultant to supervise{" "}
          <span className="font-medium text-slate-700 dark:text-slate-200">{project.name}</span>.
          They will gain access to this project only.
        </p>

        <div>
          <label className="label" htmlFor="consultant-select">Consultant</label>
          {isLoading ? (
            <div className="flex h-10 items-center text-brand"><Spinner /></div>
          ) : (
            <select
              id="consultant-select"
              className="input"
              value={selected}
              onChange={(e) => setSelected(e.target.value)}
            >
              <option value="">— None (unassign) —</option>
              {consultants.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}{c.contact_email ? ` · ${c.contact_email}` : ""}
                </option>
              ))}
            </select>
          )}
          {!isLoading && consultants.length === 0 && (
            <p className="mt-1 text-xs text-slate-400">
              No consultant organisations are registered on the platform yet.
            </p>
          )}
        </div>

        {project.consultant_tenant_name && (
          <p className="text-xs text-slate-400">
            Currently assigned: {project.consultant_tenant_name}
          </p>
        )}

        <div className="flex gap-2">
          <button
            type="submit"
            className="btn-primary flex-1"
            disabled={assign.isPending || String(selected) === String(project.consultant_tenant ?? "")}
          >
            {assign.isPending ? <Spinner /> : "Save assignment"}
          </button>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border border-slate-200 px-4 py-2 text-sm font-medium
                       text-slate-700 hover:bg-slate-50 dark:border-slate-700
                       dark:text-slate-200 dark:hover:bg-slate-700"
          >
            Cancel
          </button>
        </div>
      </form>
    </Drawer>
  );
}
