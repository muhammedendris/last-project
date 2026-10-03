import { useState } from "react";
import { useBids, useCreateBid, useProposals, useSubmitProposal, useAwardBid } from "../api/bidding.js";
import { useAuth } from "../context/AuthContext.jsx";
import { errorMessage } from "../lib/apiClient.js";
import { ROLES, TENANT_TYPES } from "../utils/roles.js";
import { formatCurrency, formatDate } from "../utils/format.js";
import Badge from "../components/ui/Badge.jsx";
import Drawer from "../components/ui/Drawer.jsx";
import EmptyState from "../components/ui/EmptyState.jsx";
import Spinner from "../components/ui/Spinner.jsx";

const EMPTY_BID = {
  title: "",
  scope_summary: "",
  evaluation_criteria: "",
  estimated_budget: "",
  submission_deadline: "",
};

export default function Bidding() {
  const { user } = useAuth();
  const { data, isLoading } = useBids();
  const createBid = useCreateBid();
  const [newOpen, setNewOpen] = useState(false);
  const [form, setForm] = useState(EMPTY_BID);
  const [error, setError] = useState("");
  const [detailBid, setDetailBid] = useState(null);
  const [proposalsBid, setProposalsBid] = useState(null);
  const [submitBid, setSubmitBid] = useState(null);

  const isClient = user?.tenant_type === TENANT_TYPES.CLIENT;
  const isContractor = user?.tenant_type === TENANT_TYPES.CONTRACTOR;
  // Posting a tender and awarding it belong to the Procurement / Bid Manager
  // alone — mirrors BID_TENDER_ROLES in apps/bidding/views.py.
  const canTender = isClient && user?.role === ROLES.PROCUREMENT_MANAGER;
  const canCreate = canTender;
  const bids = data?.results || [];
  const setF = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));

  async function submitBidForm(e) {
    e.preventDefault();
    setError("");
    try {
      await createBid.mutateAsync(form);
      setForm(EMPTY_BID);
      setNewOpen(false);
    } catch (err) {
      setError(errorMessage(err, "Could not create bid."));
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold">Bidding</h1>
          <p className="text-sm text-slate-500">{data?.count ?? 0} bid(s)</p>
        </div>
        {canCreate && <button className="btn-primary" onClick={() => setNewOpen(true)}>+ New Bid</button>}
      </div>

      {isLoading ? (
        <div className="flex h-48 items-center justify-center text-brand"><Spinner className="h-7 w-7" /></div>
      ) : bids.length === 0 ? (
        <EmptyState title="No bids yet"
          message={isContractor
            ? "Open bids posted by clients will appear here for you to submit proposals."
            : "Post a bid to invite contractors to submit competitive proposals."} />
      ) : (
        <div className="card overflow-x-auto p-0">
          <table className="min-w-full text-sm">
            <thead className="border-b border-slate-100 text-left text-slate-500 dark:border-slate-700">
              <tr>
                <th className="px-4 py-3">Title</th>
                <th className="px-4 py-3">Owner</th>
                <th className="px-4 py-3 text-right">Budget</th>
                <th className="px-4 py-3">Deadline</th>
                <th className="px-4 py-3">Status</th>
                {isClient && <th className="px-4 py-3 text-right">Proposals</th>}
                <th className="px-4 py-3"></th>
              </tr>
            </thead>
            <tbody>
              {bids.map((b) => (
                <tr key={b.id} className="border-b border-slate-50 hover:bg-slate-50 dark:border-slate-700/50 dark:hover:bg-slate-700/30">
                  <td className="px-4 py-3 font-medium">{b.title}</td>
                  <td className="px-4 py-3 text-slate-500">{b.owner_name}</td>
                  <td className="px-4 py-3 text-right text-slate-500">
                    {b.estimated_budget ? formatCurrency(b.estimated_budget) : "—"}
                  </td>
                  <td className="px-4 py-3 text-slate-500">{formatDate(b.submission_deadline)}</td>
                  <td className="px-4 py-3"><Badge status={b.status} label={b.status_display} /></td>
                  {isClient && <td className="px-4 py-3 text-right">{b.proposal_count ?? "—"}</td>}
                  <td className="px-4 py-3 text-right">
                    <div className="flex items-center justify-end gap-3">
                      <button className="text-sm font-medium text-brand hover:underline"
                        onClick={() => setDetailBid(b)}>
                        View
                      </button>
                      {isClient && (
                        <button className="text-sm font-medium text-brand hover:underline" onClick={() => setProposalsBid(b)}>
                          View proposals
                        </button>
                      )}
                      {isContractor && b.status === "open" && (
                        <button className="text-sm font-medium text-brand hover:underline" onClick={() => setSubmitBid(b)}>
                          Submit proposal
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* New bid */}
      <Drawer open={newOpen} onClose={() => setNewOpen(false)} title="New Bid">
        {error && <div className="mb-4 rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700">{error}</div>}
        <form onSubmit={submitBidForm} className="space-y-4">
          <div><label className="label">Title *</label>
            <input className="input" required value={form.title} onChange={setF("title")} /></div>
          <div><label className="label">Scope summary</label>
            <textarea className="input" rows={3} value={form.scope_summary} onChange={setF("scope_summary")} /></div>
          <div><label className="label">Evaluation criteria</label>
            <textarea className="input" rows={2} value={form.evaluation_criteria} onChange={setF("evaluation_criteria")} /></div>
          <div><label className="label">Estimated budget (ETB) *</label>
            <input className="input" type="number" min="0" step="0.01" required
              placeholder="e.g. 2750000"
              value={form.estimated_budget} onChange={setF("estimated_budget")} />
            <p className="mt-1 text-xs text-slate-400">
              Shown to contractors so they can price realistically.
            </p></div>
          <div><label className="label">Submission deadline *</label>
            <input className="input" type="datetime-local" required value={form.submission_deadline} onChange={setF("submission_deadline")} /></div>
          <button type="submit" className="btn-primary w-full"
            disabled={!form.title || !form.estimated_budget || !form.submission_deadline || createBid.isPending}>
            {createBid.isPending ? <Spinner /> : "Post bid"}
          </button>
        </form>
      </Drawer>

      {detailBid && <BidDetailDrawer bid={detailBid} onClose={() => setDetailBid(null)} />}
      {submitBid && <SubmitProposalDrawer bid={submitBid} onClose={() => setSubmitBid(null)} />}
      {proposalsBid && (
        <ProposalsDrawer bid={proposalsBid} canAward={canTender}
          onClose={() => setProposalsBid(null)} />
      )}
    </div>
  );
}

function Field({ label, children }) {
  return (
    <div>
      <div className="text-xs font-medium uppercase tracking-wide text-slate-400">{label}</div>
      <div className="mt-1 text-sm text-slate-700 dark:text-slate-200">{children}</div>
    </div>
  );
}

// Full read-only view of a bid — the detail a contractor needs before deciding
// whether to bid, including the tender documents.
function BidDetailDrawer({ bid, onClose }) {
  const docs = [
    { label: "Bill of Quantities", url: bid.boq_file },
    { label: "Specification", url: bid.spec_file },
    { label: "Drawings", url: bid.drawing_file },
  ].filter((d) => d.url);

  return (
    <Drawer open onClose={onClose} title={bid.title}>
      <div className="space-y-4">
        <div className="flex items-center gap-2">
          <Badge status={bid.status} label={bid.status_display} />
          {bid.estimated_budget && (
            <span className="text-sm font-semibold text-brand">
              {formatCurrency(bid.estimated_budget)}
            </span>
          )}
        </div>

        <div className="grid grid-cols-2 gap-4">
          <Field label="Posted by">{bid.owner_name || "—"}</Field>
          <Field label="Deadline">{formatDate(bid.submission_deadline)}</Field>
          <Field label="Estimated budget">
            {bid.estimated_budget ? formatCurrency(bid.estimated_budget) : "Not disclosed"}
          </Field>
          <Field label="Posted">{formatDate(bid.created_at)}</Field>
        </div>

        <Field label="Scope of work">
          {bid.scope_summary
            ? <p className="whitespace-pre-line">{bid.scope_summary}</p>
            : <span className="text-slate-400">No scope summary provided.</span>}
        </Field>

        <Field label="Evaluation criteria">
          {bid.evaluation_criteria
            ? <p className="whitespace-pre-line">{bid.evaluation_criteria}</p>
            : <span className="text-slate-400">Not specified.</span>}
        </Field>

        <Field label="Tender documents">
          {docs.length === 0 ? (
            <span className="text-slate-400">No documents attached.</span>
          ) : (
            <ul className="space-y-1">
              {docs.map((d) => (
                <li key={d.label}>
                  <a href={d.url} target="_blank" rel="noreferrer"
                    className="font-medium text-brand hover:underline">
                    {d.label}
                  </a>
                </li>
              ))}
            </ul>
          )}
        </Field>
      </div>
    </Drawer>
  );
}

function SubmitProposalDrawer({ bid, onClose }) {
  const submit = useSubmitProposal(bid.id);
  const [form, setForm] = useState({
    proposed_price: "", completion_schedule: "", technical_narrative: "", team_qualifications: "",
  });
  const [error, setError] = useState("");
  const setF = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));

  async function onSubmit(e) {
    e.preventDefault();
    setError("");
    try {
      await submit.mutateAsync(form);
      onClose();
    } catch (err) {
      setError(errorMessage(err, "Could not submit proposal."));
    }
  }

  return (
    <Drawer open onClose={onClose} title={`Proposal — ${bid.title}`}>
      {error && <div className="mb-4 rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700">{error}</div>}
      {bid.estimated_budget && (
        <div className="mb-4 rounded-lg bg-brand-50 px-3 py-2 text-sm text-brand dark:bg-slate-700 dark:text-slate-200">
          Client's estimated budget: <strong>{formatCurrency(bid.estimated_budget)}</strong>
        </div>
      )}
      <form onSubmit={onSubmit} className="space-y-4">
        <div><label className="label">Proposed price (ETB) *</label>
          <input className="input" type="number" min="0" step="0.01" required value={form.proposed_price} onChange={setF("proposed_price")} /></div>
        <div><label className="label">Completion schedule</label>
          <input className="input" placeholder="e.g. 10 months" value={form.completion_schedule} onChange={setF("completion_schedule")} /></div>
        <div><label className="label">Technical narrative</label>
          <textarea className="input" rows={3} value={form.technical_narrative} onChange={setF("technical_narrative")} /></div>
        <div><label className="label">Team qualifications</label>
          <textarea className="input" rows={2} value={form.team_qualifications} onChange={setF("team_qualifications")} /></div>
        <button type="submit" className="btn-primary w-full" disabled={!form.proposed_price || submit.isPending}>
          {submit.isPending ? <Spinner /> : "Submit proposal"}
        </button>
      </form>
    </Drawer>
  );
}

function ProposalsDrawer({ bid, onClose, canAward = false }) {
  const { data, isLoading } = useProposals({ bid: bid.id });
  const award = useAwardBid(bid.id);
  const [error, setError] = useState("");
  const proposals = data?.results || [];
  const awarded = bid.status === "awarded";

  async function onAward(proposal) {
    setError("");
    try {
      await award.mutateAsync({ proposal_id: proposal.id, contract_value: proposal.proposed_price });
      onClose();
    } catch (err) {
      setError(errorMessage(err, "Could not award bid."));
    }
  }

  return (
    <Drawer open onClose={onClose} title={`Proposals — ${bid.title}`}>
      {error && <div className="mb-4 rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700">{error}</div>}
      {isLoading ? (
        <div className="flex h-32 items-center justify-center text-brand"><Spinner /></div>
      ) : proposals.length === 0 ? (
        <EmptyState title="No proposals yet" message="Contractors have not submitted proposals for this bid." />
      ) : (
        <div className="space-y-3">
          {proposals.map((p) => (
            <div key={p.id} className="rounded-lg border border-slate-200 p-3 dark:border-slate-700">
              <div className="flex items-center justify-between">
                <span className="font-medium">{p.contractor_name}</span>
                <Badge status={p.status} label={p.status_display} />
              </div>
              <div className="mt-1 text-sm text-slate-600 dark:text-slate-300">
                {formatCurrency(p.proposed_price)}
                {p.completion_schedule ? ` · ${p.completion_schedule}` : ""}
              </div>
              {p.technical_narrative && <p className="mt-1 text-xs text-slate-500">{p.technical_narrative}</p>}
              {!awarded && canAward && (
                <button className="btn-primary mt-3 w-full" disabled={award.isPending} onClick={() => onAward(p)}>
                  {award.isPending ? <Spinner /> : "Award to this contractor"}
                </button>
              )}
            </div>
          ))}
        </div>
      )}
    </Drawer>
  );
}
