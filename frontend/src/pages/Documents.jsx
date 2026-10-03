import { useState } from "react";
import { useDocuments, useUploadDocument } from "../api/documents.js";
import { useProjects } from "../api/projects.js";
import { useAuth } from "../context/AuthContext.jsx";
import { errorMessage } from "../lib/apiClient.js";
import { ROLES } from "../utils/roles.js";
import { formatDate } from "../utils/format.js";
import Drawer from "../components/ui/Drawer.jsx";
import EmptyState from "../components/ui/EmptyState.jsx";
import Spinner from "../components/ui/Spinner.jsx";

const DOC_TYPES = [
  { value: "contract", label: "Contract" },
  { value: "drawing", label: "Drawing" },
  { value: "approval", label: "Approval" },
  { value: "report", label: "Report" },
  { value: "boq", label: "Bill of Quantities" },
  { value: "other", label: "Other" },
];

function humanSize(bytes) {
  const n = Number(bytes || 0);
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / (1024 * 1024)).toFixed(1)} MB`;
}

export default function Documents() {
  const { user } = useAuth();
  const { data, isLoading } = useDocuments();
  const { data: projects } = useProjects();
  const upload = useUploadDocument();
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({ title: "", doc_type: "other", project: "" });
  const [file, setFile] = useState(null);
  const [error, setError] = useState("");

  // Every role except the view-only client may upload (backend DOCUMENT_WRITE_ROLES).
  const canWrite = !!user && user.role !== ROLES.CLIENT_VIEWER;
  const docs = data?.results || [];
  const projectList = projects?.results || [];
  const setF = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));

  async function submit(e) {
    e.preventDefault();
    setError("");
    if (!file) {
      setError("Please choose a file to upload.");
      return;
    }
    try {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("title", form.title || file.name);
      fd.append("doc_type", form.doc_type);
      if (form.project) fd.append("project", form.project);
      await upload.mutateAsync(fd);
      setForm({ title: "", doc_type: "other", project: "" });
      setFile(null);
      setOpen(false);
    } catch (err) {
      setError(errorMessage(err, "Could not upload document."));
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold">Documents</h1>
          <p className="text-sm text-slate-500">{data?.count ?? 0} document(s)</p>
        </div>
        {canWrite && <button className="btn-primary" onClick={() => setOpen(true)}>+ Upload</button>}
      </div>

      {isLoading ? (
        <div className="flex h-48 items-center justify-center text-brand"><Spinner className="h-7 w-7" /></div>
      ) : docs.length === 0 ? (
        <EmptyState title="No documents yet"
          message="Upload contracts, drawings, approvals and reports. Files are stored per-tenant and capped at 10 MB." />
      ) : (
        <div className="card overflow-x-auto p-0">
          <table className="min-w-full text-sm">
            <thead className="border-b border-slate-100 text-left text-slate-500 dark:border-slate-700">
              <tr>
                <th className="px-4 py-3">Title</th>
                <th className="px-4 py-3">Type</th>
                <th className="px-4 py-3">Size</th>
                <th className="px-4 py-3">Uploaded by</th>
                <th className="px-4 py-3">Date</th>
                <th className="px-4 py-3"></th>
              </tr>
            </thead>
            <tbody>
              {docs.map((d) => (
                <tr key={d.id} className="border-b border-slate-50 hover:bg-slate-50 dark:border-slate-700/50 dark:hover:bg-slate-700/30">
                  <td className="px-4 py-3 font-medium">{d.title}</td>
                  <td className="px-4 py-3">
                    <span className="inline-flex rounded-full bg-brand-50 px-2.5 py-0.5 text-xs font-medium text-brand">
                      {d.doc_type_display}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-slate-500">{humanSize(d.size_bytes)}</td>
                  <td className="px-4 py-3 text-slate-500">{d.uploaded_by_name || "—"}</td>
                  <td className="px-4 py-3 text-slate-500">{formatDate(d.created_at)}</td>
                  <td className="px-4 py-3 text-right">
                    {d.file_url && (
                      <a href={d.file_url} target="_blank" rel="noreferrer"
                        className="text-sm font-medium text-brand hover:underline">Download</a>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <Drawer open={open} onClose={() => setOpen(false)} title="Upload document">
        {error && <div className="mb-4 rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700">{error}</div>}
        <form onSubmit={submit} className="space-y-4">
          <div>
            <label className="label">File *</label>
            <input className="input" type="file" onChange={(e) => setFile(e.target.files?.[0] || null)} />
          </div>
          <div>
            <label className="label">Title</label>
            <input className="input" placeholder="Defaults to file name" value={form.title} onChange={setF("title")} />
          </div>
          <div>
            <label className="label">Type</label>
            <select className="input" value={form.doc_type} onChange={setF("doc_type")}>
              {DOC_TYPES.map((t) => <option key={t.value} value={t.value}>{t.label}</option>)}
            </select>
          </div>
          <div>
            <label className="label">Project (optional)</label>
            <select className="input" value={form.project} onChange={setF("project")}>
              <option value="">—</option>
              {projectList.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
          </div>
          <button type="submit" className="btn-primary w-full" disabled={!file || upload.isPending}>
            {upload.isPending ? <Spinner /> : "Upload"}
          </button>
        </form>
      </Drawer>
    </div>
  );
}
