import { useEffect, useState } from "react";
import { useParams, useSearchParams } from "react-router-dom";
import { useCertificates, useCertificate, useRaiseCertificate, useCertificateAction } from "../api/payments.js";
import { useProjects } from "../api/projects.js";
import { useAuth } from "../context/AuthContext.jsx";
import { errorMessage } from "../lib/apiClient.js";
import { ROLES } from "../utils/roles.js";
import { formatCurrency, formatDate } from "../utils/format.js";
import Badge from "../components/ui/Badge.jsx";
import Drawer from "../components/ui/Drawer.jsx";
import EmptyState from "../components/ui/EmptyState.jsx";

const emptyItem = () => ({ description: "", unit: "", quantity: "1", rate: "" });
const itemAmount = (item) => Math.round((Number(item.quantity) * Number(item.rate) + Number.EPSILON) * 100) / 100;
const total = (items) => items.reduce((sum, item) => sum + itemAmount(item), 0).toFixed(2);

function WorkItems({ items, onChange }) {
  return <fieldset className="space-y-3"><legend className="label">Measured work items</legend>
    {items.map((item, index) => <div key={index} className="rounded-xl border border-slate-200 p-3 dark:border-slate-700">
      <div className="mb-2 flex items-center justify-between"><span className="text-xs text-slate-500">Item {index + 1}</span>{items.length > 1 && <button type="button" className="text-xs text-rose-600" onClick={() => onChange(items.filter((_, i) => i !== index))}>Remove item</button>}</div>
      <div className="grid grid-cols-2 gap-3">{[["description", "Work description"], ["unit", "Unit"], ["quantity", "Measured quantity"], ["rate", "Unit rate (ETB)"]].map(([key, label]) => <label key={key} className={key === "description" ? "col-span-2" : ""}><span className="label">{label}</span><input className="input" required type={["quantity", "rate"].includes(key) ? "number" : "text"} min={key === "quantity" ? "0.001" : "0"} step={key === "quantity" ? "0.001" : "0.01"} value={item[key]} onChange={(e) => onChange(items.map((old, i) => i === index ? { ...old, [key]: e.target.value } : old))} /></label>)}</div>
      <p className="mt-2 text-right text-sm font-medium">{formatCurrency(itemAmount(item))}</p>
    </div>)}
    <button className="btn-ghost" type="button" onClick={() => onChange([...items, emptyItem()])}>+ Add work item</button>
    <p className="text-right font-semibold">Claimed total: {formatCurrency(total(items))}</p>
  </fieldset>;
}

function CertificateDetails({ certificate }) {
  return <div className="space-y-4">
    <div className="rounded-lg bg-slate-50 p-3 text-sm dark:bg-slate-700/40"><p className="font-medium">{certificate.certificate_number} · {certificate.project_name}</p><p className="mt-1">{certificate.period_description}</p><p className="mt-2">Claimed: {formatCurrency(certificate.claimed_amount)} · Approved: {certificate.approved_amount ? formatCurrency(certificate.approved_amount) : "Awaiting verification"}</p></div>
    {(certificate.work_items || []).length > 0 && <div><h3 className="mb-2 text-sm font-semibold">Measured work</h3><ul className="space-y-2">{certificate.work_items.map((item, i) => <li key={i} className="rounded-lg border border-slate-200 p-3 text-sm dark:border-slate-700"><p className="font-medium">{item.description}</p><p className="text-slate-500">{item.quantity} {item.unit} × {formatCurrency(item.rate)} = {formatCurrency(item.amount)}</p>{certificate.approved_work_items?.[i] && <p className="mt-1">Approved: {certificate.approved_work_items[i].quantity} {item.unit}</p>}</li>)}</ul></div>}
    {certificate.consultant_notes && <p className="text-sm"><strong>Consultant notes:</strong> {certificate.consultant_notes}</p>}
    {certificate.settlement && <div className="rounded-lg bg-blue-50 p-3 text-sm dark:bg-blue-950/30"><strong>{certificate.settlement.number}</strong><p>{formatCurrency(certificate.settlement.amount)} · {certificate.settlement.method.replaceAll("_", " ")}</p><p>Reference: {certificate.settlement.reference || "Not provided"}</p></div>}
    {(certificate.history || []).length > 0 && <details><summary className="cursor-pointer text-sm font-semibold">Approval history</summary><ol className="mt-3 space-y-3">{certificate.history.map((entry, i) => <li key={i} className="border-l-2 border-slate-200 pl-3 text-sm dark:border-slate-700"><p className="capitalize">{entry.action} · {entry.actor || "System"}</p><time className="text-xs text-slate-500">{new Date(entry.created_at).toLocaleString()}</time>{entry.details?.notes && <p>{entry.details.notes}</p>}</li>)}</ol></details>}
  </div>;
}

export default function Payments() {
  const { user } = useAuth();
  const { data, isLoading, error: loadError } = useCertificates();
  const { data: projects } = useProjects();
  const raise = useRaiseCertificate();
  const verify = useCertificateAction("verify");
  const resubmit = useCertificateAction("resubmit");
  const recordPayment = useCertificateAction("record-payment");
  const [params] = useSearchParams();
  const { id: routeId } = useParams();
  const requestedCertificate = params.get("certificate") || routeId;
  const { data: linkedCertificate, error: linkedError } = useCertificate(requestedCertificate);
  const [raiseOpen, setRaiseOpen] = useState(false);
  const blank = () => ({ project: "", period_description: "", work_items: [emptyItem()] });
  const [raiseForm, setRaiseForm] = useState(blank);
  const [act, setAct] = useState(null);
  const [form, setForm] = useState({});
  const [error, setError] = useState("");
  const [confirmOver, setConfirmOver] = useState(false);
  const certs = data?.results || [];
  const role = user?.role;
  const projectList = (projects?.results || []).filter((project) => project.status === "in_progress" && project.contractor_tenant === user?.tenant && project.consultant_tenant);

  useEffect(() => {
    if (requestedCertificate && linkedCertificate) setAct({ cert: linkedCertificate, type: "view" });
  }, [requestedCertificate, linkedCertificate]);

  useEffect(() => {
    setAct((current) => {
      const latest = current && data?.results?.find((item) => item.id === current.cert.id);
      return latest ? { ...current, cert: latest } : current;
    });
  }, [data]);

  function openAction(cert, type) {
    setError(""); setConfirmOver(false);
    setForm({ approve: "true", notes: "", method: "bank_transfer", reference: "",
      approved_amount: cert.claimed_amount, quantities: (cert.work_items || []).map((item) => item.quantity),
      period_description: cert.period_description, work_items: cert.work_items?.length ? cert.work_items.map((item) => ({ ...item })) : [emptyItem()] });
    setAct({ cert, type });
  }

  async function submitRaise(event) {
    event.preventDefault(); setError("");
    try { await raise.mutateAsync({ ...raiseForm, project: Number(raiseForm.project), claimed_amount: total(raiseForm.work_items) }); setRaiseForm(blank()); setRaiseOpen(false); }
    catch (err) { setError(errorMessage(err)); }
  }

  async function submitAction(event) {
    event.preventDefault(); setError("");
    try {
      const id = act.cert.id;
      if (act.type === "verify") await verify.mutateAsync({ id, approve: form.approve === "true", notes: form.notes,
        ...(act.cert.work_items?.length ? { approved_quantities: form.quantities } : { approved_amount: form.approved_amount || null }) });
      if (act.type === "resubmit") await resubmit.mutateAsync({ id, work_items: form.work_items, claimed_amount: total(form.work_items), period_description: form.period_description });
      if (act.type === "record-payment") await recordPayment.mutateAsync({ id, notes: form.notes, method: form.method, reference: form.reference, force: confirmOver && !!form.force });
      setAct(null);
    } catch (err) {
      if (err?.response?.data?.error?.error_code === "budget_confirmation_required") setConfirmOver(true);
      setError(errorMessage(err));
    }
  }

  const pending = verify.isPending || resubmit.isPending || recordPayment.isPending;
  return <div className="space-y-6">
    <div className="page-header"><div><h1 className="text-2xl font-semibold">Payment certificates</h1><p className="text-sm text-slate-500">{data?.count ?? 0} certificate(s)</p></div>{role === ROLES.SITE_ENGINEER && <button className="btn-primary" onClick={() => { setError(""); setRaiseOpen(true); }}>+ Raise certificate</button>}</div>
    {loadError && <p role="alert" className="text-rose-600">{errorMessage(loadError)}</p>}
    {linkedError && <p role="alert" className="text-rose-600">{errorMessage(linkedError)}</p>}
    {isLoading ? <p role="status">Loading certificates...</p> : !certs.length ? <EmptyState title="No certificates yet" message="Site engineers submit measured work, consultants verify it, and finance records payment." /> : <div className="card table-scroll p-0"><table className="min-w-full text-sm"><thead><tr>{["Certificate", "Project", "Claimed", "Approved", "Status", "Actions"].map((label) => <th key={label} className="px-4 py-3 text-left">{label}</th>)}</tr></thead><tbody>{certs.map((cert) => <tr key={cert.id} className="border-b border-slate-100 dark:border-slate-700">
      <td className="px-4 py-3"><button className="font-medium text-brand dark:text-blue-300" onClick={() => openAction(cert, "view")}>{cert.certificate_number}</button></td><td className="px-4 py-3">{cert.project_name}</td><td className="px-4 py-3">{formatCurrency(cert.claimed_amount)}</td><td className="px-4 py-3">{cert.approved_amount ? formatCurrency(cert.approved_amount) : "—"}</td><td className="px-4 py-3"><Badge status={cert.status} label={cert.status_display} /></td><td className="px-4 py-3">
      {role === ROLES.CONSULTANT && cert.status === "pending_verification" && <button className="text-brand dark:text-blue-300" onClick={() => openAction(cert, "verify")}>Verify</button>}
      {role === ROLES.SITE_ENGINEER && cert.status === "revision_required" && <button className="text-brand dark:text-blue-300" onClick={() => openAction(cert, "resubmit")}>Resubmit</button>}
      {role === ROLES.FINANCE_CONTROLLER && cert.status === "pending_payment" && <button className="text-brand dark:text-blue-300" onClick={() => openAction(cert, "record-payment")}>Record payment</button>}
      </td></tr>)}</tbody></table></div>}
    <Drawer open={raiseOpen} onClose={() => setRaiseOpen(false)} title="Raise payment certificate"><form onSubmit={submitRaise} className="space-y-4">
      {error && <p role="alert" className="text-sm text-rose-600">{error}</p>}
      <label className="block"><span className="label">Active project</span><select className="input" required value={raiseForm.project} onChange={(e) => setRaiseForm({ ...raiseForm, project: e.target.value })}><option value="">Select a project...</option>{projectList.map((project) => <option key={project.id} value={project.id}>{project.name}</option>)}</select></label>
      {!projectList.length && <p className="text-sm text-slate-500">A client must appoint your organisation and a consultant to an active project before you can submit a certificate.</p>}
      <label className="block"><span className="label">Work period</span><input className="input" value={raiseForm.period_description} onChange={(e) => setRaiseForm({ ...raiseForm, period_description: e.target.value })} placeholder="e.g. April 2026 works" /></label>
      <WorkItems items={raiseForm.work_items} onChange={(work_items) => setRaiseForm({ ...raiseForm, work_items })} />
      <button className="btn-primary w-full" disabled={raise.isPending || !raiseForm.project || Number(total(raiseForm.work_items)) <= 0}>{raise.isPending ? "Submitting..." : "Submit for verification"}</button>
    </form></Drawer>
    <Drawer open={!!act} onClose={() => setAct(null)} title={act?.type === "view" ? "Certificate details" : act?.type === "verify" ? "Verify certificate" : act?.type === "resubmit" ? "Revise certificate" : "Record payment"}>
      {act && <><CertificateDetails certificate={act.cert} />{act.type !== "view" && <form onSubmit={submitAction} className="mt-5 space-y-4">
        {error && <p role="alert" className="text-sm text-rose-600">{error}</p>}
        {act.type === "verify" && <>
          <label className="block"><span className="label">Decision</span><select className="input" value={form.approve} onChange={(e) => setForm({ ...form, approve: e.target.value })}><option value="true">Approve</option><option value="false">Return for revision</option></select></label>
          {form.approve === "true" && (act.cert.work_items?.length ? <fieldset className="space-y-3"><legend className="label">Approved quantities</legend>{act.cert.work_items.map((item, i) => <label key={i} className="block"><span className="label">{item.description} ({item.unit}, claimed {item.quantity})</span><input className="input" type="number" required min="0" max={item.quantity} step="0.001" value={form.quantities[i]} onChange={(e) => setForm({ ...form, quantities: form.quantities.map((quantity, index) => index === i ? e.target.value : quantity) })} /></label>)}<p className="font-semibold">Approved total: {formatCurrency(total(act.cert.work_items.map((item, i) => ({ ...item, quantity: form.quantities[i] }))))}</p></fieldset> : <label className="block"><span className="label">Approved amount (ETB)</span><input className="input" type="number" min="0.01" max={act.cert.claimed_amount} step="0.01" required value={form.approved_amount} onChange={(e) => setForm({ ...form, approved_amount: e.target.value })} /></label>)}
        </>}
        {act.type === "resubmit" && <><label className="block"><span className="label">Work period</span><input className="input" value={form.period_description} onChange={(e) => setForm({ ...form, period_description: e.target.value })} /></label><WorkItems items={form.work_items} onChange={(work_items) => setForm({ ...form, work_items })} /></>}
        {act.type === "record-payment" && <><label className="block"><span className="label">Payment method</span><select className="input" value={form.method} onChange={(e) => setForm({ ...form, method: e.target.value })}>{[["bank_transfer", "Bank transfer"], ["cheque", "Cheque"], ["cash", "Cash"], ["mobile_money", "Mobile money"]].map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label><label className="block"><span className="label">Transaction reference</span><input className="input" maxLength={120} value={form.reference} onChange={(e) => setForm({ ...form, reference: e.target.value })} /></label><p className="text-xs text-slate-500">Record a payment already made through your bank or chosen payment method.</p></>}
        {act.type !== "resubmit" && <label className="block"><span className="label">Notes {act.type === "verify" ? "(required for reductions or rejection)" : ""}</span><textarea className="input" rows={3} value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} /></label>}
        {confirmOver && <label className="flex items-start gap-2 rounded-lg bg-amber-50 p-3 text-sm text-amber-900 dark:bg-amber-950/30 dark:text-amber-200"><input type="checkbox" required checked={!!form.force} onChange={(e) => setForm({ ...form, force: e.target.checked })} />I confirm this payment may exceed the remaining project budget.</label>}
        <button className="btn-primary w-full" disabled={pending}>{pending ? "Saving..." : "Confirm"}</button>
      </form>}</>}
    </Drawer>
  </div>;
}
