import { useState } from "react";
import { useUpdateProject } from "../../api/projects.js";
import { useUsers } from "../../api/users.js";
import Drawer from "../ui/Drawer.jsx";
import { errorMessage } from "../../lib/apiClient.js";

export default function ProjectEditDrawer({ project, onClose }) {
  const update = useUpdateProject(String(project.id));
  const { data } = useUsers();
  const [form, setForm] = useState({ name: project.name, description: project.description, location: project.location,
    start_date: project.start_date, end_date: project.end_date, manager: project.manager || "", site_engineer: project.site_engineer || "" });
  const [error, setError] = useState("");
  async function submit(event) {
    event.preventDefault(); setError("");
    try { await update.mutateAsync({ ...form, manager: form.manager || null, site_engineer: form.site_engineer || null, row_version: project.row_version }); onClose(); }
    catch (err) { setError(errorMessage(err)); }
  }
  return <Drawer open onClose={onClose} title="Edit project"><form onSubmit={submit} className="space-y-4">
    {error && <p role="alert" className="text-sm text-rose-600">{error}</p>}
    {[["name", "Project name"], ["location", "Location"], ["description", "Description"], ["start_date", "Start date"], ["end_date", "End date"]].map(([key, label]) => <label key={key} className="block"><span className="label">{label}</span><input className="input" type={key.includes("date") ? "date" : "text"} required={["name", "start_date", "end_date"].includes(key)} min={key === "end_date" ? form.start_date : undefined} value={form[key]} onChange={(e) => setForm({ ...form, [key]: e.target.value })} /></label>)}
    {[["manager", "Project manager"], ["site_engineer", "Site engineer"]].map(([key, label]) => <label key={key} className="block"><span className="label">{label}</span><select className="input" value={form[key]} onChange={(e) => setForm({ ...form, [key]: e.target.value })}><option value="">Unassigned</option>{(data?.results || []).map((user) => <option key={user.id} value={user.id}>{user.full_name}</option>)}</select></label>)}
    <button className="btn-primary w-full" disabled={update.isPending}>{update.isPending ? "Saving..." : "Save changes"}</button>
  </form></Drawer>;
}
