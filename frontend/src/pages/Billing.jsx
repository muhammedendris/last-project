import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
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
      <div className="mb-1 flex flex-wrap justify-between gap-2 text-sm">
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
  const canManage = hasRole(user, ADMIN_ROLES);
  const { data: usage, isLoading } = useUsage();
  const { data: subscription } = useSubscription();
  const { data: plans } = usePlans();
  const subscribe = useSubscribe();
  const verifyChapa = useVerifyChapa();
  const [searchParams, setSearchParams] = useSearchParams();
  const [error, setError] = useState("");
  const [notice, setNotice] = useState(null); // { tone: "success" | "info" | "error", text }
  const [confirmedPayment, setConfirmedPayment] = useState(null);
  const [verificationAttempt, setVerificationAttempt] = useState(0);
  const [confirming, setConfirming] = useState(false);
  const [pendingCode, setPendingCode] = useState("");
  const [pendingTxRef, setPendingTxRef] = useState(() =>
    typeof window === "undefined" ? "" : sessionStorage.getItem("wcpms_pending_chapa_tx_ref") || ""
  );

  const planList = Array.isArray(plans) ? plans : [];
  const returnedTxRef = searchParams.get("tx_ref");
  const activeTxRef = returnedTxRef || pendingTxRef;

  // Keep Chapa's hosted success page open so the customer can use Chapa's own
  // receipt controls. This tab verifies in the background and activates the plan.
  // returnedTxRef also supports checkout sessions created before this behavior.
  useEffect(() => {
    const txRef = activeTxRef;
    if (!txRef) return undefined;

    let cancelled = false;
    const wait = (milliseconds) => new Promise((resolve) => setTimeout(resolve, milliseconds));

    async function confirmPayment() {
      setConfirming(true);
      let lastError = null;

      // Ten minutes is long enough for the customer to complete the test flow,
      // inspect Chapa's success page and download its receipt.
      for (let attempt = 0; attempt < 120 && !cancelled; attempt += 1) {
        try {
          const txn = await verifyChapa.mutateAsync(txRef);
          if (cancelled) return;
          if (txn.status === "success") {
            setConfirmedPayment(txn);
            sessionStorage.removeItem("wcpms_pending_chapa_tx_ref");
            setPendingTxRef("");
            // Keep the reference so refreshing this confirmation can safely
            // reload the verified payment without charging or applying it again.
            setSearchParams((previous) => {
              const next = new URLSearchParams(previous);
              next.set("tx_ref", txRef);
              return next;
            }, { replace: true });
            setNotice(null);
            setConfirming(false);
            return;
          }
          lastError = null;
        } catch (err) {
          if (cancelled) return;
          lastError = err;
        }
        await wait(5000);
      }

      if (!cancelled) {
        setNotice({
          tone: "error",
          text: lastError
            ? errorMessage(lastError, "Could not confirm the payment yet.")
            : "Payment is still awaiting confirmation. Check again before starting another payment.",
        });
        setConfirming(false);
      }
    }

    confirmPayment();
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeTxRef, verificationAttempt]);

  async function choosePlan(plan) {
    setError("");
    setNotice(null);
    setConfirmedPayment(null);
    setPendingTxRef("");
    setSearchParams((previous) => {
      const next = new URLSearchParams(previous);
      next.delete("tx_ref");
      return next;
    }, { replace: true });
    setPendingCode(plan.code);
    const isFree = Number(plan.price_monthly) === 0;
    const chapaTab = isFree ? null : window.open("about:blank", "_blank");
    try {
      const result = await subscribe.mutateAsync({
        plan_code: plan.code,
        provider: isFree ? "manual" : "chapa",
      });
      if (result?.checkout_url) {
        sessionStorage.setItem("wcpms_pending_chapa_tx_ref", result.tx_ref);
        if (!chapaTab) {
          // Resume verification on Back, after the checkout page has been
          // viewed. Do not start background requests in a tab that is leaving.
          window.location.assign(result.checkout_url);
          return;
        }
        setPendingTxRef(result.tx_ref);
        setNotice({
          tone: "info",
          text: "Chapa opened in a new tab. Complete payment and download Chapa's receipt there; this page will activate your plan automatically.",
        });
        chapaTab.opener = null;
        chapaTab.location.href = result.checkout_url;
        return;
      }
      chapaTab?.close();
      setNotice({ tone: "success", text: `You are now on the ${plan.name} plan.` });
    } catch (err) {
      chapaTab?.close();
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
          <Spinner /> Waiting for Chapa payment. Its receipt page will remain open after success…
        </div>
      )}

      {confirmedPayment && (
        <section aria-labelledby="payment-confirmation-title" className="card border-emerald-200 dark:border-emerald-800">
          <h2 id="payment-confirmation-title" className="text-lg font-semibold text-emerald-700 dark:text-emerald-300">
            Payment successful
          </h2>
          <p className="mt-1 text-sm text-slate-500">
            Your {confirmedPayment.plan_name} plan is active. Chapa's receipt stays in the checkout tab, where you can view or download it.
          </p>
          <dl className="mt-4 grid grid-cols-1 gap-4 text-sm sm:grid-cols-2">
            <div>
              <dt className="text-slate-500">Amount paid</dt>
              <dd className="mt-1 font-medium">{confirmedPayment.currency} {formatNumber(confirmedPayment.amount, 2)}</dd>
            </div>
            <div>
              <dt className="text-slate-500">Confirmed on</dt>
              <dd className="mt-1 font-medium">{formatDate(confirmedPayment.verified_at)}</dd>
            </div>
            <div>
              <dt className="text-slate-500">Payment reference</dt>
              <dd className="mt-1 break-all font-medium">{confirmedPayment.tx_ref}</dd>
            </div>
            {confirmedPayment.chapa_reference && (
              <div>
                <dt className="text-slate-500">Chapa reference</dt>
                <dd className="mt-1 break-all font-medium">{confirmedPayment.chapa_reference}</dd>
              </div>
            )}
          </dl>
          <Link className="btn-primary mt-5 inline-flex" to="/dashboard">Continue to dashboard</Link>
        </section>
      )}

      {notice && (
        <div className={`rounded-lg px-3 py-2 text-sm ${
          notice.tone === "success"
            ? "bg-emerald-50 text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-300"
            : notice.tone === "info"
              ? "bg-blue-50 text-blue-700 dark:bg-blue-950/40 dark:text-blue-300"
              : "bg-rose-50 text-rose-700 dark:bg-rose-950/40 dark:text-rose-300"
        }`}>
          {notice.text}
          {notice.tone === "error" && activeTxRef && !confirming && (
            <button type="button" className="ml-2 font-semibold underline" onClick={() => {
              setNotice(null);
              setVerificationAttempt((attempt) => attempt + 1);
            }}>
              Check payment again
            </button>
          )}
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
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 2xl:grid-cols-4">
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
