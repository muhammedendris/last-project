import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import {
  usePlans,
  useUsage,
  useSubscription,
  useSubscribe,
  useVerifyChapa,
} from "../api/billing.js";
import { useAuth } from "../context/AuthContext.jsx";
import { errorMessage } from "../lib/apiClient.js";
import { hasRole, ROLES } from "../utils/roles.js";
import { formatCurrency, formatDate, formatNumber } from "../utils/format.js";
import Spinner from "../components/ui/Spinner.jsx";

const ADMIN_ROLES = [ROLES.CLIENT_ADMIN, ROLES.CONTRACTOR_ADMIN, ROLES.CONSULTANT];

function UsageBar({ label, used, limit }) {
  const unlimited = limit == null;
  const pct = unlimited ? 0 : Math.min(100, Math.round((used / Math.max(limit, 1)) * 100));
  const tone = pct >= 90 ? "bg-status-blocked" : pct >= 75 ? "bg-status-atrisk" : "bg-status-healthy";
  return (
    <div>
      <div className="mb-1 flex justify-between text-sm">
        <span className="text-slate-500">{label}</span>
        <span className="font-medium">
          {formatNumber(used, 0)} / {unlimited ? "∞" : formatNumber(limit, 0)}
        </span>
      </div>
      <div className="h-2 w-full overflow-hidden rounded-full bg-slate-100 dark:bg-slate-700">
        <div className={`h-full rounded-full ${unlimited ? "bg-status-healthy" : tone}`}
          style={{ width: unlimited ? "8%" : `${pct}%` }} />
      </div>
    </div>
  );
}

export default function Billing() {
  const { user } = useAuth();
  const { data: usage, isLoading } = useUsage();
  const { data: subscription } = useSubscription();
  const { data: plans } = usePlans();
  const subscribe = useSubscribe();
  const verifyChapa = useVerifyChapa();
  const [searchParams, setSearchParams] = useSearchParams();
  const [error, setError] = useState("");
  const [notice, setNotice] = useState(null); // { tone: "success" | "error", text }
  const [confirming, setConfirming] = useState(false);
  const [pendingCode, setPendingCode] = useState("");
  const settledRef = useRef("");

  const canManage = hasRole(user, ADMIN_ROLES);
  const planList = Array.isArray(plans) ? plans : [];

  // Chapa sends the shopper back to /billing?tx_ref=… — settle it here. Chapa
  // also calls the backend's callback_url, but that cannot reach localhost, so
  // in development this is what actually activates the plan. Verification is
  // idempotent server-side, so both paths racing is harmless.
  useEffect(() => {
    const txRef = searchParams.get("tx_ref");
    if (!txRef || settledRef.current === txRef) return;
    settledRef.current = txRef; // StrictMode runs effects twice; settle only once

    // Drop tx_ref up front so a refresh cannot replay it and the effect cannot
    // re-enter while the request is still in flight.
    const next = new URLSearchParams(searchParams);
    next.delete("tx_ref");
    setSearchParams(next, { replace: true });

    // A local flag rather than the mutation's own isPending: under StrictMode
    // the remount leaves that observer stuck true, which froze the plan buttons
    // and left the "confirming" spinner up next to the success banner.
    setConfirming(true);
    verifyChapa
      .mutateAsync(txRef)
      .then((txn) =>
        setNotice(
          txn.status === "success"
            ? { tone: "success", text: `Payment confirmed — you are now on the ${txn.plan_name} plan.` }
            : { tone: "error", text: "That payment was not completed, so your plan is unchanged." }
        )
      )
      .catch((err) =>
        setNotice({ tone: "error", text: errorMessage(err, "Could not confirm the payment.") })
      )
      .finally(() => setConfirming(false));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [searchParams]);

  async function choosePlan(plan) {
    setError("");
    setNotice(null);
    setPendingCode(plan.code);
    const isFree = Number(plan.price_monthly) === 0;
    try {
      const result = await subscribe.mutateAsync({
        plan_code: plan.code,
        provider: isFree ? "manual" : "chapa",
      });
      if (result?.checkout_url) {
        // Hand off to Chapa. The plan changes only once we verify on return.
        window.location.assign(result.checkout_url);
        return;
      }
      setNotice({ tone: "success", text: `You are now on the ${plan.name} plan.` });
    } catch (err) {
      setError(errorMessage(err, "Could not change plan."));
    } finally {
      setPendingCode("");
    }
  }

  if (isLoading) {
    return <div className="flex h-48 items-center justify-center text-brand"><Spinner className="h-7 w-7" /></div>;
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Billing &amp; Subscription</h1>
        <p className="text-sm text-slate-500">Manage your plan and monitor usage against quotas.</p>
      </div>

      {confirming && (
        <div className="flex items-center gap-2 rounded-lg bg-brand-50 px-3 py-2 text-sm text-brand">
          <Spinner /> Confirming your payment with Chapa…
        </div>
      )}

      {notice && (
        <div className={`rounded-lg px-3 py-2 text-sm ${
          notice.tone === "success"
            ? "bg-emerald-50 text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-300"
            : "bg-rose-50 text-rose-700 dark:bg-rose-950/40 dark:text-rose-300"
        }`}>
          {notice.text}
        </div>
      )}

      {error && <div className="rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700">{error}</div>}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        {/* Current plan */}
        <div className="card lg:col-span-1">
          <div className="text-sm text-slate-500">Current plan</div>
          <div className="mt-1 text-2xl font-semibold text-brand">{usage?.plan_name}</div>
          <div className="mt-1">
            <span className="inline-flex rounded-full bg-brand-50 px-2.5 py-0.5 text-xs font-medium text-brand">
              {usage?.status}
            </span>
          </div>
          {subscription?.current_period_end && (
            <p className="mt-3 text-sm text-slate-500">
              Renews {formatDate(subscription.current_period_end)}
            </p>
          )}
          {subscription?.provider && subscription.provider !== "manual" && (
            <p className="mt-1 text-xs capitalize text-slate-400">
              Paid via {subscription.provider}
            </p>
          )}
        </div>

        {/* Usage */}
        <div className="card lg:col-span-2 space-y-4">
          <h3 className="font-semibold">Usage</h3>
          {usage && (
            <>
              <UsageBar label="Projects" used={usage.projects.used} limit={usage.projects.limit} />
              <UsageBar label="Users" used={usage.users.used} limit={usage.users.limit} />
              <UsageBar label="Storage (MB)" used={usage.storage_mb.used} limit={usage.storage_mb.limit} />
            </>
          )}
        </div>
      </div>

      {/* Plan catalogue */}
      <div>
        <h3 className="mb-3 font-semibold">Available plans</h3>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {planList.map((p) => {
            const current = p.code === usage?.plan;
            const isFree = Number(p.price_monthly) === 0;
            return (
              <div key={p.id}
                className={`card flex flex-col ${current ? "ring-2 ring-brand" : ""}`}>
                <div className="text-lg font-semibold">{p.name}</div>
                <div className="mt-1 text-2xl font-bold text-brand">
                  {isFree ? "Free" : formatCurrency(p.price_monthly)}
                  {!isFree && <span className="text-sm font-normal text-slate-400">/mo</span>}
                </div>
                <ul className="mt-3 flex-1 space-y-1 text-sm text-slate-500">
                  <li>{p.max_projects == null ? "Unlimited" : p.max_projects} projects</li>
                  <li>{p.max_users == null ? "Unlimited" : p.max_users} users</li>
                  <li>{p.max_storage_mb == null ? "Unlimited" : `${formatNumber(p.max_storage_mb)} MB`} storage</li>
                  {p.features?.support && <li className="capitalize">{p.features.support} support</li>}
                </ul>
                {current ? (
                  <div className="mt-4 rounded-lg bg-brand-50 py-2 text-center text-sm font-medium text-brand">
                    Current plan
                  </div>
                ) : canManage ? (
                  <button className="btn-primary mt-4 w-full"
                    disabled={subscribe.isPending || confirming}
                    onClick={() => choosePlan(p)}>
                    {pendingCode === p.code
                      ? <Spinner />
                      : isFree ? "Switch to Free" : "Pay with Chapa"}
                  </button>
                ) : (
                  <div className="mt-4 text-center text-xs text-slate-400">Admins only</div>
                )}
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
