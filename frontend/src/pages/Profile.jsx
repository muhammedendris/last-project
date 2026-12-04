import { useState } from "react";
import { Link } from "react-router-dom";
import { useAuth } from "../context/AuthContext.jsx";
import { useSubscription } from "../api/billing.js";
import { useUpdateProfile, useChangePassword } from "../api/profile.js";
import TenantStatusBadge from "../components/ui/TenantStatusBadge.jsx";
import { errorMessage } from "../lib/apiClient.js";
import { formatDate } from "../utils/format.js";
import { ROLES } from "../utils/roles.js";

function SubscriptionSummary() {
  const { data: subscription, isPending, isError, isFetching, refetch } = useSubscription();

  return (
    <section className="card space-y-4" aria-labelledby="profile-subscription-heading">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 id="profile-subscription-heading" className="font-semibold">Plan subscription</h2>
          <p className="text-sm text-slate-500 dark:text-slate-400">This plan applies to your whole workspace.</p>
        </div>
        <Link to="/billing" className="btn-secondary">View billing</Link>
      </div>
      {isPending ? (
        <p role="status" className="text-sm text-slate-500 dark:text-slate-400">Loading subscription...</p>
      ) : isError ? (
        <div className="flex flex-wrap items-center gap-3">
          <p role="alert" className="text-sm text-rose-600 dark:text-rose-400">Could not load your subscription.</p>
          <button type="button" className="btn-secondary" disabled={isFetching} onClick={() => refetch()}>Try again</button>
        </div>
      ) : subscription ? (
        <dl className="grid gap-4 sm:grid-cols-3">
          <div>
            <dt className="text-sm text-slate-500 dark:text-slate-400">Current plan</dt>
            <dd className="mt-1 font-semibold">{subscription.plan_detail.name}</dd>
          </div>
          <div>
            <dt className="text-sm text-slate-500 dark:text-slate-400">Status</dt>
            <dd className="mt-1"><TenantStatusBadge status={subscription.status} /></dd>
          </div>
          <div>
            <dt className="text-sm text-slate-500 dark:text-slate-400">Current period ends</dt>
            <dd className="mt-1 font-medium">
              {subscription.current_period_end ? formatDate(subscription.current_period_end) : "No end date"}
            </dd>
          </div>
        </dl>
      ) : (
        <p className="text-sm text-slate-500 dark:text-slate-400">No subscription was found for this workspace.</p>
      )}
    </section>
  );
}

export default function Profile() {
  const { user, setUser } = useAuth();
  const update = useUpdateProfile();
  const changePassword = useChangePassword();
  const [form, setForm] = useState({ full_name: user.full_name || "", department: user.department || "", phone: user.phone || "" });
  const [avatar, setAvatar] = useState(null);
  const [passwords, setPasswords] = useState({ current_password: "", new_password: "", new_password_confirm: "" });
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [passwordMessage, setPasswordMessage] = useState("");
  const [passwordError, setPasswordError] = useState("");

  async function save(event) {
    event.preventDefault(); setError(""); setMessage("");
    if (avatar && avatar.size > 10 * 1024 * 1024) { setError("Choose a photo smaller than 10 MB."); return; }
    const payload = new FormData();
    Object.entries(form).forEach(([key, value]) => payload.append(key, value));
    if (avatar) payload.append("avatar", avatar);
    try { setUser(await update.mutateAsync(payload)); setMessage("Your profile has been updated."); }
    catch (err) { setError(errorMessage(err)); }
  }

  async function savePassword(event) {
    event.preventDefault(); setPasswordError(""); setPasswordMessage("");
    if (passwords.new_password !== passwords.new_password_confirm) { setPasswordError("New passwords do not match."); return; }
    try {
      await changePassword.mutateAsync(passwords);
      setPasswords({ current_password: "", new_password: "", new_password_confirm: "" });
      setPasswordMessage("Your password has been changed.");
    } catch (err) { setPasswordError(errorMessage(err)); }
  }

  return <div className="space-y-6">
    <div><h1 className="text-2xl font-semibold">Your profile</h1><p className="text-sm text-slate-500">Manage your personal details and account password.</p></div>
    {user.tenant != null && user.role !== ROLES.SUPER_ADMIN && <SubscriptionSummary />}
    <div className="grid gap-6 xl:grid-cols-2">
      <form onSubmit={save} className="card space-y-4">
        <h2 className="font-semibold">Personal details</h2>
        <div className="flex items-center gap-4">
          {user.avatar ? <img src={user.avatar} alt="Your profile" className="h-16 w-16 rounded-2xl object-cover" /> : <div className="flex h-16 w-16 items-center justify-center rounded-2xl bg-brand-50 text-2xl text-brand">{user.full_name?.[0]}</div>}
          <div className="min-w-0"><p className="break-all text-sm">{user.email}</p><p className="text-xs text-slate-500">{user.role_display}</p></div>
        </div>
        {error && <p role="alert" className="text-sm text-rose-600">{error}</p>}
        {message && <p role="status" className="text-sm text-emerald-600">{message}</p>}
        {[["full_name", "Full name", 120], ["department", "Department", 120], ["phone", "Phone number", 30]].map(([key, label, max]) => <label key={key} className="block"><span className="label">{label}</span><input className="input" required={key === "full_name"} maxLength={max} type={key === "phone" ? "tel" : "text"} value={form[key]} onChange={(e) => setForm({ ...form, [key]: e.target.value })} /></label>)}
        <label className="block"><span className="label">Profile photo (up to 10 MB)</span><input className="input" type="file" accept="image/png,image/jpeg,image/webp" onChange={(e) => setAvatar(e.target.files?.[0] || null)} /></label>
        <button className="btn-primary" disabled={update.isPending}>{update.isPending ? "Saving..." : "Save profile"}</button>
      </form>
      <form onSubmit={savePassword} className="card space-y-4 self-start">
        <h2 className="font-semibold">Change password</h2>
        {passwordError && <p role="alert" className="text-sm text-rose-600">{passwordError}</p>}
        {passwordMessage && <p role="status" className="text-sm text-emerald-600">{passwordMessage}</p>}
        {[["current_password", "Current password"], ["new_password", "New password"], ["new_password_confirm", "Confirm new password"]].map(([key, label]) => <label key={key} className="block"><span className="label">{label}</span><input className="input" type="password" autoComplete={key === "current_password" ? "current-password" : "new-password"} minLength={key === "current_password" ? undefined : 8} required value={passwords[key]} onChange={(e) => setPasswords({ ...passwords, [key]: e.target.value })} /></label>)}
        <p className="text-xs text-slate-500">Use at least 8 characters and avoid common passwords or personal information.</p>
        <button className="btn-primary" disabled={changePassword.isPending}>{changePassword.isPending ? "Updating..." : "Update password"}</button>
      </form>
    </div>
  </div>;
}
