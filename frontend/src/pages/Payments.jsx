import { useState } from "react";
import { useCertificates, useRaiseCertificate, useCertificateAction } from "../api/payments.js";
import { useProjects } from "../api/projects.js";
import { useAuth } from "../context/AuthContext.jsx";
import { errorMessage } from "../lib/apiClient.js";
import { ROLES } from "../utils/roles.js";
import { formatCurrency, formatDate } from "../utils/format.js";
import Badge from "../components/ui/Badge.jsx";
import Drawer from "../components/ui/Drawer.jsx";
import EmptyState from "../components/ui/EmptyState.jsx";
import Spinner from "../components/ui/Spinner.jsx";

export default function Payments() {
  const { user } = useAuth();
  const { data, isLoading } = useCertificates();
  const { data: projects } = useProjects();
  const raise = useRaiseCertificate();
  const verify = useCertificateAction("verify");
  const resubmit = useCertificateAction("resubmit");
  const recordPayment = useCertificateAction("record-payment");

  const [raiseOpen, setRaiseOpen] = useState(false);
  const [raiseForm, setRaiseForm] = useState({ project: "", claimed_amount: "", period_description: "" });
  const [act, setAct] = useState(null); // { cert, type }
  const [actForm, setActForm] = useState({});
  const [error, setError] = useState("");

  const role = user?.role;
  const certs = data?.results || [];
  const projectList = projects?.results || [];
  const setR = (k) => (e) => setRaiseForm((f) => ({ ...f, [k]: e.target.value }));

  async function submitRaise(e) {
    e.preventDefault();
    setError("");
    try {
      await raise.mutateAsync({
        project: Number(raiseForm.project),
        claimed_amount: raiseForm.claimed_amount,
        period_description: raiseForm.period_description,
      });
      setRaiseForm({ project: "", claimed_amount: "", period_description: "" });
      setRaiseOpen(false);
    } catch (err) {
      setError(errorMessage(err, "Could not raise certificate."));
    }
  }

  function openAction(cert, type) {
    setError("");
    setActForm(type === "verify" ? { approve: "true", approved_amount: "", notes: "" } : {});
    setAct({ cert, type });
  }

  async function submitAction(e) {
    e.preventDefault();
    setError("");
    const id = act.cert.id;
    try {
      if (act.type === "verify") {
        await verify.mutateAsync({
          id,
          approve: actForm.approve === "true",
          notes: actForm.notes || "",
          approved_amount: actForm.approved_amount || null,
        });
      } else if (act.type === "resubmit") {
        await resubmit.mutateAsync({
          id,
          claimed_amount: actForm.claimed_amount || null,
          period_description: actForm.period_description || "",
        });
      } else if (act.type === "record-payment") {
        await recordPayment.mutateAsync({ id, notes: actForm.notes || "" });
      }
      setAct(null);
    } catch (err) {
      setError(errorMessage(err, "Action failed."));
    }
  }

  const pending = verify.isPending || resubmit.isPending || recordPayment.isPending;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold">Payment Certificates</h1>
          <p className="text-sm text-slate-500">{data?.count ?? 0} certificate(s)</p>
        </div>
        {role === ROLES.SITE_ENGINEER && (
          <button className="btn-primary" onClick={() => setRaiseOpen(true)}>+ Raise Certificate</button>
        )}
      </div>

      {isLoading ? (
        <div className="flex h-48 items-center justify-center text-brand"><Spinner className="h-7 w-7" /></div>
      ) : certs.length === 0 ? (
        <EmptyState title="No certificates yet"
          message="Site engineers raise payment certificates; consultants verify them and finance records payment." />
      ) : (
        <div className="card overflow-x-auto p-0">
          <table className="min-w-full text-sm">
            <thead className="border-b border-slate-100 text-left text-slate-500 dark:border-slate-700">
              <tr>
                <th className="px-4 py-3">Number</th>
                <th className="px-4 py-3">Project</th>
                <th className="px-4 py-3 text-right">Claimed</th>
                <th className="px-4 py-3 text-right">Approved</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3"></th>
              </tr>
            </thead>
            <tbody>
              {certs.map((c) => (
                <tr key={c.id} className="border-b border-slate-50 hover:bg-slate-50 dark:border-slate-700/50 dark:hover:bg-slate-700/30">
                  <td className="px-4 py-3 font-mono text-xs text-slate-500">{c.certificate_number}</td>
                  <td className="px-4 py-3 font-medium">{c.project_name}</td>
                  <td className="px-4 py-3 text-right">{formatCurrency(c.claimed_amount)}</td>
                  <td className="px-4 py-3 text-right">{c.approved_amount ? formatCurrency(c.approved_amount) : "—"}</td>
                  <td className="px-4 py-3"><Badge status={c.status} label={c.status_display} /></td>
                  <td className="px-4 py-3 text-right">
                    {role === ROLES.CONSULTANT && c.status === "pending_verification" && (
                      <button className="text-sm font-medium text-brand hover:underline" onClick={() => openAction(c, "verify")}>Verify</button>
                    )}
                    {role === ROLES.SITE_ENGINEER && c.status === "revision_required" && (
                      <button className="text-sm font-medium text-brand hover:underline" onClick={() => openAction(c, "resubmit")}>Resubmit</button>
                    )}
                    {role === ROLES.FINANCE_CONTROLLER && c.status === "pending_payment" && (
                      <button className="text-sm font-medium text-brand hover:underline" onClick={() => openAction(c, "record-payment")}>Record payment</button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Raise certificate */}
      <Drawer open={raiseOpen} onClose={() => setRaiseOpen(false)} title="Raise payment certificate">
        {error && <div className="mb-4 rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700">{error}</div>}
        <form onSubmit={submitRaise} className="space-y-4">
          <div>
            <label className="label">Project *</label>
            <select className="input" required value={raiseForm.project} onChange={setR("project")}>
              <option value="">Select a project…</option>
              {projectList.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
          </div>
          <div>
            <label className="label">Claimed amount (ETB) *</label>
            <input className="input" type="number" min="0" step="0.01" required value={raiseForm.claimed_amount} onChange={setR("claimed_amount")} />
          </div>
          <div>
            <label className="label">Period description</label>
            <input className="input" placeholder="e.g. April 2026 works" value={raiseForm.period_description} onChange={setR("period_description")} />
          </div>
          <button type="submit" className="btn-primary w-full" disabled={!raiseForm.project || !raiseForm.claimed_amount || raise.isPending}>
            {raise.isPending ? <Spinner /> : "Raise certificate"}
          </button>
        </form>
      </Drawer>

      {/* Workflow action */}
      <Drawer open={!!act} onClose={() => setAct(null)}
        title={act?.type === "verify" ? "Verify certificate" : act?.type === "resubmit" ? "Resubmit certificate" : "Record payment"}>
        {error && <div className="mb-4 rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700">{error}</div>}
        {act && (
          <form onSubmit={submitAction} className="space-y-4">
            <div className="rounded-lg bg-slate-50 px-3 py-2 text-sm dark:bg-slate-700/40">
              {act.cert.certificate_number} · {act.cert.project_name} · {formatCurrency(act.cert.claimed_amount)}
            </div>

            {act.type === "verify" && (
              <>
                <div>
                  <label className="label">Decision</label>
                  <select className="input" value={actForm.approve} onChange={(e) => setActForm((f) => ({ ...f, approve: e.target.value }))}>
                    <option value="true">Approve</option>
                    <option value="false">Reject (request revision)</option>
                  </select>
                </div>
                {actForm.approve === "true" && (
                  <div>
                    <label className="label">Approved amount (optional, for partial approval)</label>
                    <input className="input" type="number" min="0" step="0.01" value={actForm.approved_amount}
                      onChange={(e) => setActForm((f) => ({ ...f, approved_amount: e.target.value }))} />
                  </div>
                )}
                <div>
                  <label className="label">Notes</label>
                  <textarea className="input" rows={3} value={actForm.notes}
                    onChange={(e) => setActForm((f) => ({ ...f, notes: e.target.value }))} />
                </div>
              </>
            )}

            {act.type === "resubmit" && (
              <>
                <div>
                  <label className="label">Revised claimed amount (ETB)</label>
                  <input className="input" type="number" min="0" step="0.01" value={actForm.claimed_amount || ""}
                    onChange={(e) => setActForm((f) => ({ ...f, claimed_amount: e.target.value }))} />
                </div>
                <div>
                  <label className="label">Period description</label>
                  <input className="input" value={actForm.period_description || ""}
                    onChange={(e) => setActForm((f) => ({ ...f, period_description: e.target.value }))} />
                </div>
              </>
            )}

            {act.type === "record-payment" && (
              <div>
                <label className="label">Payment notes</label>
                <textarea className="input" rows={3} value={actForm.notes || ""}
                  onChange={(e) => setActForm((f) => ({ ...f, notes: e.target.value }))} />
              </div>
            )}

            <button type="submit" className="btn-primary w-full" disabled={pending}>
              {pending ? <Spinner /> : "Confirm"}
            </button>
          </form>
        )}
      </Drawer>
    </div>
  );
}
