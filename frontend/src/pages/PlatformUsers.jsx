import { useState } from "react";
import { usePlatformUsers, usePlatformTenantOptions, useSavePlatformUser } from "../api/platform.js";
import { useAuth } from "../context/AuthContext.jsx";
import { errorMessage } from "../lib/apiClient.js";
import { CLIENT_ROLES, ROLES, ROLE_LABELS } from "../utils/roles.js";
import Drawer from "../components/ui/Drawer.jsx";
import Icon from "../components/ui/Icon.jsx";
import EmptyState from "../components/ui/EmptyState.jsx";
import { FilterSelect, PlatformLoadState, PlatformPagination, usePlatformFilters } from "../components/platform/PlatformControls.jsx";

function rolesFor(type) {
  if (type === "client") return CLIENT_ROLES;
  if (type === "contractor") return [ROLES.CONTRACTOR_ADMIN, ROLES.CONTRACTOR_PM, ROLES.SITE_ENGINEER];
  if (type === "consultant") return [ROLES.CONSULTANT];
  return [ROLES.SUPER_ADMIN];
}

export default function PlatformUsers() {
  const { filters, change, search, setSearch } = usePlatformFilters();
  const query = usePlatformUsers(filters);
  const tenants = usePlatformTenantOptions();
  const [editing, setEditing] = useState(null);
  const [notice, setNotice] = useState("");
  return <div className="space-y-5">
    <div className="page-header"><div><h1>User administration</h1><p className="text-sm text-slate-500">Manage accounts, roles and access across organisations.</p></div>
      <button className="btn-primary" onClick={() => setEditing({})}><Icon name="plus" className="h-4 w-4" />Add user</button></div>
    {notice && <p role="status" className="rounded-lg bg-emerald-50 p-3 text-sm text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-300">{notice}</p>}
    <div className="card grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
      <label className="text-xs font-medium text-slate-500">Search users<input className="input mt-1" aria-label="Search users" placeholder="Name, email or organisation" value={search} onChange={(event) => setSearch(event.target.value)} /></label>
      <FilterSelect label="Organisation filter" value={filters.tenant} onChange={(value) => change("tenant", value)}><option value="">All organisations</option>{(tenants.data || []).map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</FilterSelect>
      <FilterSelect label="Role filter" value={filters.role} onChange={(value) => change("role", value)}><option value="">All roles</option>{Object.entries(ROLE_LABELS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</FilterSelect>
      <FilterSelect label="Account status" value={filters.is_active} onChange={(value) => change("is_active", value)}><option value="">All accounts</option><option value="true">Active</option><option value="false">Disabled</option></FilterSelect>
    </div>
    <PlatformLoadState query={query} noun="users" />
    {!query.isLoading && !query.error && (query.data?.results.length ? <>
      <div className="card table-scroll p-0"><table className="min-w-full text-sm"><thead><tr className="border-b border-slate-100 text-left text-slate-500 dark:border-slate-700">{["User", "Organisation", "Role", "Access", "Action"].map((title) => <th key={title} className="px-4 py-3">{title}</th>)}</tr></thead>
        <tbody>{query.data.results.map((user) => <tr key={user.id} className="border-b border-slate-100 last:border-0 dark:border-slate-700">
          <td className="px-4 py-3"><p className="font-medium">{user.full_name}</p><p className="text-xs text-slate-500">{user.email}</p></td><td className="px-4 py-3">{user.tenant_name}</td><td className="px-4 py-3">{user.role_display}</td>
          <td className="px-4 py-3"><span className={user.is_active ? "text-emerald-600 dark:text-emerald-400" : "text-slate-500"}>{user.is_active ? "Active" : "Disabled"}</span></td>
          <td className="px-4 py-3"><button className="btn-ghost" aria-label={`Edit ${user.full_name}`} onClick={() => setEditing(user)}>Edit</button></td>
        </tr>)}</tbody></table></div><PlatformPagination data={query.data} onPage={(page) => change("page", page)} />
    </> : <EmptyState title="No users match" message="Adjust your search or filters." />)}
    {editing && <UserEditor user={editing} tenants={tenants.data || []} tenantQuery={tenants} onClose={() => setEditing(null)} onSaved={() => { setNotice(editing.id ? "User account updated." : "User created. Their credentials can now be used to sign in."); setEditing(null); }} />}
  </div>;
}

function UserEditor({ user, tenants, tenantQuery, onClose, onSaved }) {
  const { user: actor } = useAuth();
  const [form, setForm] = useState({ full_name: user.full_name || "", email: user.email || "", tenant: user.id ? String(user.tenant ?? "platform") : "", role: user.role || "", is_active: user.is_active ?? true, password: "" });
  const [error, setError] = useState("");
  const save = useSavePlatformUser();
  const selectedTenant = tenants.find((item) => String(item.id) === form.tenant);
  const options = rolesFor(selectedTenant?.tenant_type || user.tenant_type);
  const ownAccount = user.id === actor?.id;
  const set = (key, value) => setForm((current) => ({ ...current, [key]: value }));
  async function submit(event) {
    event.preventDefault(); setError("");
    const payload = { ...form, tenant: form.tenant === "platform" ? null : Number(form.tenant) };
    if (user.id) { payload.id = user.id; delete payload.password; }
    try { await save.mutateAsync(payload); onSaved(); } catch (err) { setError(errorMessage(err)); }
  }
  return <Drawer open title={user.id ? "Edit user" : "Add user"} onClose={onClose}>
    <form className="space-y-4" onSubmit={submit}>
      {error && <p role="alert" className="rounded-lg bg-rose-50 p-3 text-sm text-rose-700 dark:bg-rose-950/40 dark:text-rose-300">{error}</p>}
      {tenantQuery.error && <p role="alert" className="text-sm text-rose-600">Organisations could not be loaded. <button type="button" className="underline" onClick={() => tenantQuery.refetch()}>Retry</button></p>}
      <div><label className="label" htmlFor="platform-user-name">Full name</label><input id="platform-user-name" className="input" required value={form.full_name} onChange={(event) => set("full_name", event.target.value)} /></div>
      <div><label className="label" htmlFor="platform-user-email">Email</label><input id="platform-user-email" className="input" type="email" required value={form.email} onChange={(event) => set("email", event.target.value)} /></div>
      <div><label className="label" htmlFor="platform-user-tenant">Organisation</label><select id="platform-user-tenant" className="input" required disabled={!!user.id} value={form.tenant} onChange={(event) => {
        const tenant = tenants.find((item) => String(item.id) === event.target.value);
        setForm((current) => ({ ...current, tenant: event.target.value, role: rolesFor(tenant?.tenant_type)[0] }));
      }}><option value="">Choose an organisation</option><option value="platform">Platform administration</option>{tenants.map((tenant) => <option key={tenant.id} value={tenant.id}>{tenant.name}{tenant.is_active ? "" : " (suspended)"}</option>)}</select></div>
      <div><label className="label" htmlFor="platform-user-role">Role</label><select id="platform-user-role" className="input" required disabled={!form.tenant || ownAccount} value={form.role} onChange={(event) => set("role", event.target.value)}><option value="">Choose a role</option>{options.map((role) => <option key={role} value={role}>{ROLE_LABELS[role]}</option>)}</select></div>
      {!user.id && <div><label className="label" htmlFor="platform-user-password">Initial password</label><input id="platform-user-password" className="input" required minLength={8} type="password" autoComplete="new-password" value={form.password} onChange={(event) => set("password", event.target.value)} /><p className="mt-1 text-xs text-slate-500">Share this password with the account holder. They can change it in their profile.</p></div>}
      <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={form.is_active} disabled={ownAccount} onChange={(event) => set("is_active", event.target.checked)} />Account active</label>
      {user.id && <p className="text-xs text-slate-500">Disabling an account blocks sign-in and existing sessions. The organisation must retain an active administrator.</p>}
      <button className="btn-primary w-full" disabled={save.isPending || !form.tenant || tenantQuery.isLoading}>{save.isPending ? "Saving…" : user.id ? "Save user" : "Create user"}</button>
    </form>
  </Drawer>;
}
