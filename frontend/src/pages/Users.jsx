import { useEffect, useMemo, useState } from "react";
import {
  useUsers,
  useCreateUser,
  useUpdateUser,
  useAssignableRoles,
} from "../api/users.js";
import { useAuth } from "../context/AuthContext.jsx";
import { errorMessage } from "../lib/apiClient.js";
import {
  creatableSubuserRoles,
  isTenantAdmin,
  ROLE_LABELS,
} from "../utils/roles.js";
import Drawer from "../components/ui/Drawer.jsx";
import EmptyState from "../components/ui/EmptyState.jsx";
import Spinner from "../components/ui/Spinner.jsx";

// Human-readable summary of who each tenant type may invite, shown under the
// dropdown so an admin understands the boundary rather than just hitting it.
const BOUNDARY_HINT = {
  client:
    "As a Client Admin you can add Procurement / Bid Managers, Budget / Finance Controllers and view-only Clients.",
  contractor:
    "As a Contractor Admin you can add Contractor Project Managers and Site Engineers.",
  consultant:
    "As a Consultant Admin you can add further Consultant / Quality Controllers.",
};

export default function Users() {
  const { user } = useAuth();
  const { data, isLoading } = useUsers();
  const { data: assignable, isLoading: rolesLoading } = useAssignableRoles();
  const createUser = useCreateUser();
  const updateUser = useUpdateUser();
  const [open, setOpen] = useState(false);
  const [error, setError] = useState("");

  const canManage = isTenantAdmin(user);
  const tenantType = user?.tenant_type;

  // Role options come from the backend matrix (single source of truth); the
  // mirrored table in utils/roles.js is the fallback while that request is in
  // flight or if it fails, so the form still works.
  const roleOptions = useMemo(() => {
    if (assignable?.roles?.length) return assignable.roles;
    return creatableSubuserRoles(tenantType).map((value) => ({
      value,
      label: ROLE_LABELS[value] || value,
    }));
  }, [assignable, tenantType]);

  const EMPTY = {
    email: "",
    full_name: "",
    role: "",
    department: "",
    phone: "",
    password: "",
  };
  const [form, setForm] = useState(EMPTY);

  // Default the dropdown to the first permitted role once the options resolve.
  useEffect(() => {
    if (!form.role && roleOptions.length) {
      setForm((f) => ({ ...f, role: roleOptions[0].value }));
    }
  }, [roleOptions, form.role]);

  const users = data?.results || [];
  const setF = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));

  function resetForm() {
    setForm({ ...EMPTY, role: roleOptions[0]?.value || "" });
  }

  async function submit(e) {
    e.preventDefault();
    setError("");
    // Guard client-side too: never POST a role outside the tenant's boundary.
    if (!roleOptions.some((r) => r.value === form.role)) {
      setError("Select a role your organisation is allowed to assign.");
      return;
    }
    try {
      await createUser.mutateAsync(form);
      resetForm();
      setOpen(false);
    } catch (err) {
      setError(errorMessage(err, "Could not create member."));
    }
  }

  async function toggleActive(u) {
    setError("");
    try {
      await updateUser.mutateAsync({ id: u.id, is_active: !u.is_active });
    } catch (err) {
      setError(errorMessage(err, "Could not update member."));
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold">Members</h1>
          <p className="text-sm text-slate-500">
            {data?.count ?? 0} member(s) in your organisation
          </p>
        </div>
        {canManage && (
          <button className="btn-primary" onClick={() => setOpen(true)}>
            + Add Member
          </button>
        )}
      </div>

      {error && (
        <div className="rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700">{error}</div>
      )}

      {isLoading ? (
        <div className="flex h-48 items-center justify-center text-brand">
          <Spinner className="h-7 w-7" />
        </div>
      ) : users.length === 0 ? (
        <EmptyState
          title="No members"
          message="Add teammates to collaborate in your workspace."
        />
      ) : (
        <div className="card overflow-x-auto p-0">
          <table className="min-w-full text-sm">
            <thead className="border-b border-slate-100 text-left text-slate-500 dark:border-slate-700">
              <tr>
                <th className="px-4 py-3">Name</th>
                <th className="px-4 py-3">Email</th>
                <th className="px-4 py-3">Role</th>
                <th className="px-4 py-3">Status</th>
                {canManage && <th className="px-4 py-3"></th>}
              </tr>
            </thead>
            <tbody>
              {users.map((u) => (
                <tr
                  key={u.id}
                  className="border-b border-slate-50 hover:bg-slate-50 dark:border-slate-700/50 dark:hover:bg-slate-700/30"
                >
                  <td className="px-4 py-3 font-medium">{u.full_name}</td>
                  <td className="px-4 py-3 text-slate-500">{u.email}</td>
                  <td className="px-4 py-3">
                    {u.role_display || ROLE_LABELS[u.role] || u.role}
                  </td>
                  <td className="px-4 py-3">
                    <span
                      className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-medium ${
                        u.is_active
                          ? "bg-emerald-100 text-emerald-700"
                          : "bg-slate-100 text-slate-600"
                      }`}
                    >
                      {u.is_active ? "Active" : "Inactive"}
                    </span>
                  </td>
                  {canManage && (
                    <td className="px-4 py-3 text-right">
                      {u.id !== user.id && (
                        <button
                          className="text-sm font-medium text-brand hover:underline"
                          disabled={updateUser.isPending}
                          onClick={() => toggleActive(u)}
                        >
                          {u.is_active ? "Deactivate" : "Activate"}
                        </button>
                      )}
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <Drawer open={open} onClose={() => setOpen(false)} title="Add member">
        {error && (
          <div className="mb-4 rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700">
            {error}
          </div>
        )}
        <form onSubmit={submit} className="space-y-4">
          <div>
            <label className="label" htmlFor="member-name">
              Full name *
            </label>
            <input
              id="member-name"
              className="input"
              required
              value={form.full_name}
              onChange={setF("full_name")}
            />
          </div>
          <div>
            <label className="label" htmlFor="member-email">
              Email *
            </label>
            <input
              id="member-email"
              className="input"
              type="email"
              required
              value={form.email}
              onChange={setF("email")}
            />
          </div>
          <div>
            <label className="label" htmlFor="member-role">
              Role *
            </label>
            <select
              id="member-role"
              className="input"
              required
              value={form.role}
              onChange={setF("role")}
              disabled={rolesLoading || roleOptions.length === 0}
              aria-describedby="member-role-hint"
            >
              {roleOptions.map((r) => (
                <option key={r.value} value={r.value}>
                  {r.label}
                </option>
              ))}
            </select>
            <p id="member-role-hint" className="mt-1 text-xs text-slate-500">
              {BOUNDARY_HINT[tenantType] ||
                "Only roles valid for your organisation type are listed."}
            </p>
          </div>
          <div>
            <label className="label" htmlFor="member-dept">
              Department
            </label>
            <input
              id="member-dept"
              className="input"
              value={form.department}
              onChange={setF("department")}
            />
          </div>
          <div>
            <label className="label" htmlFor="member-phone">
              Phone
            </label>
            <input
              id="member-phone"
              className="input"
              value={form.phone}
              onChange={setF("phone")}
            />
          </div>
          <div>
            <label className="label" htmlFor="member-password">
              Temporary password *
            </label>
            <input
              id="member-password"
              className="input"
              type="password"
              minLength={8}
              required
              value={form.password}
              onChange={setF("password")}
            />
            <p className="mt-1 text-xs text-slate-500">
              At least 8 characters. The member can change it from their profile
              after signing in.
            </p>
          </div>
          <button
            type="submit"
            className="btn-primary w-full"
            disabled={
              !form.email ||
              !form.full_name ||
              !form.password ||
              !form.role ||
              createUser.isPending
            }
          >
            {createUser.isPending ? <Spinner /> : "Add member"}
          </button>
        </form>
      </Drawer>
    </div>
  );
}
