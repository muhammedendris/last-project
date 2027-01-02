import { useEffect, useRef, useState } from "react";
import { useNavigate, Link } from "react-router-dom";
import { api, errorMessage } from "../lib/apiClient.js";
import Spinner from "../components/ui/Spinner.jsx";
import OtpInput from "../components/ui/OtpInput.jsx";
import ThemeToggle from "../components/ui/ThemeToggle.jsx";
import Icon from "../components/ui/Icon.jsx";

const TENANT_TYPES = [
  { value: "client", label: "Client / Owner (e.g. university)" },
  { value: "contractor", label: "Contractor" },
  { value: "consultant", label: "Consultant" },
];

export default function Register() {
  const navigate = useNavigate();
  const [step, setStep] = useState("details"); // "details" | "otp"
  const [form, setForm] = useState({
    organization_name: "",
    tenant_type: "client",
    full_name: "",
    email: "",
    password: "",
    password_confirm: "",
  });
  const [code, setCode] = useState("");
  const [error, setError] = useState("");
  const [info, setInfo] = useState("");
  const [sendFailed, setSendFailed] = useState(false);
  const [loading, setLoading] = useState(false);
  const [resending, setResending] = useState(false);
  // Guard against re-submitting the same code (e.g. after a wrong-code error).
  const lastAttemptedCode = useRef("");

  const update = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));

  // The backend reports `delivered:false` when the mail never left the server,
  // which is the one case where "check your inbox" would be a lie. The code
  // itself only ever reaches the user by email.
  const deliveryFailed = (data) => data?.delivered === false;

  // Auto-verify as soon as the 6th digit is entered (no Verify button).
  useEffect(() => {
    if (step !== "otp" || code.length < 6 || loading || resending) return;
    if (lastAttemptedCode.current === code) return;
    lastAttemptedCode.current = code;
    onSubmitOtp();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [code, step, loading, resending]);

  async function onSubmitDetails(e) {
    e.preventDefault();
    setError("");
    if (form.password !== form.password_confirm) {
      setError("Passwords do not match.");
      return;
    }
    setLoading(true);
    try {
      const { data } = await api.post("/auth/register/", form);
      const failed = deliveryFailed(data);
      setInfo(failed ? "" : `We sent a 6-digit code to ${data.email} to verify it's you. Check your inbox or spam folder.`);
      setSendFailed(failed);
      setStep("otp");
    } catch (err) {
      setError(errorMessage(err, "Registration failed."));
    } finally {
      setLoading(false);
    }
  }

  async function onSubmitOtp(e) {
    if (e) e.preventDefault();
    if (loading) return;
    setError("");
    setLoading(true);
    try {
      await api.post("/auth/register/verify/", { email: form.email, code });
      // FREQ-1: account created → send the user to sign in.
      navigate("/login", { replace: true, state: { registered: true } });
    } catch (err) {
      setError(errorMessage(err, "That code is incorrect."));
    } finally {
      setLoading(false);
    }
  }

  async function onResend() {
    if (resending) return;
    setError("");
    setInfo("");
    setResending(true);
    try {
      const { data } = await api.post("/auth/register/resend/", { email: form.email });
      setCode("");
      lastAttemptedCode.current = "";
      const failed = deliveryFailed(data);
      setInfo(failed ? "" : "A fresh code is on its way. Check your inbox or spam folder.");
      setSendFailed(failed);
    } catch (err) {
      setError(errorMessage(err, "Couldn't resend the code."));
    } finally {
      setResending(false);
    }
  }

  return (
    <div className="auth-page auth-surface relative flex items-center justify-center">
      <Link to="/" className="absolute left-5 top-6 inline-flex items-center gap-2 text-sm font-semibold text-slate-700 dark:text-slate-200"><span className="flex h-8 w-8 items-center justify-center rounded-lg bg-brand text-white">W<span className="text-gold">.</span></span> WCPMS</Link>
      <div className="absolute right-4 top-4">
        <ThemeToggle />
      </div>

      <div className="card w-full max-w-lg sm:p-8">
        <div className="mb-6 flex items-center gap-3">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-brand text-lg font-bold text-white">
            W
          </div>
          <div>
            <h1 className="text-xl font-semibold">
              {step === "details" ? "Create your organisation" : "Verify your email"}
            </h1>
            <p className="text-sm text-slate-500 dark:text-slate-400">
              {step === "details" ? "Start with the Free plan — upgrade anytime." : "One quick step to secure your account."}
            </p>
          </div>
        </div>

        {error && (
          <div className="mb-4 rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700 dark:bg-rose-950/40 dark:text-rose-300">
            {error}
          </div>
        )}

        {step === "details" && (
          <form onSubmit={onSubmitDetails} className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div className="sm:col-span-2">
              <label className="label">Organisation name</label>
              <input className="input" required value={form.organization_name} onChange={update("organization_name")} />
            </div>
            <div className="sm:col-span-2">
              <label className="label">Organisation type</label>
              <select className="input" value={form.tenant_type} onChange={update("tenant_type")}>
                {TENANT_TYPES.map((t) => (
                  <option key={t.value} value={t.value}>{t.label}</option>
                ))}
              </select>
            </div>
            <div className="sm:col-span-2">
              <label className="label">Your full name</label>
              <input className="input" required value={form.full_name} onChange={update("full_name")} />
            </div>
            <div className="sm:col-span-2">
              <label className="label">Email</label>
              <input className="input" type="email" required value={form.email} onChange={update("email")} autoComplete="email" />
            </div>
            <div>
              <label className="label">Password</label>
              <input className="input" type="password" required minLength={8} value={form.password}
                onChange={update("password")} autoComplete="new-password" />
            </div>
            <div>
              <label className="label">Confirm password</label>
              <input className="input" type="password" required minLength={8} value={form.password_confirm}
                onChange={update("password_confirm")} autoComplete="new-password" />
            </div>
            <div className="sm:col-span-2">
              <button type="submit" className="btn-primary w-full" disabled={loading}>
                {loading ? <Spinner /> : "Create account"}
              </button>
            </div>
          </form>
        )}

        {step === "otp" && (
          <form onSubmit={onSubmitOtp} className="space-y-4" noValidate>
            {info && <p className="text-sm text-slate-500 dark:text-slate-400">{info}</p>}

            {sendFailed && (
              <div role="alert" className="rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-800 dark:bg-amber-950/40 dark:text-amber-300">
                We couldn't send your verification email. Try “Resend code”. If this
                continues, contact support so we can check the email service.
              </div>
            )}

            <OtpInput value={code} onChange={setCode} disabled={loading} />

            <div className="min-h-10 text-center text-sm" role="status" aria-live="polite">
              {loading ? (
                <span className="inline-flex items-center gap-2 text-slate-500 dark:text-slate-400">
                  <Spinner /> Verifying your code...
                </span>
              ) : error ? null : (
                <span className="text-slate-400">The code is verified automatically once all 6 digits are entered.</span>
              )}
            </div>

            <div className="flex items-center justify-between text-sm">
              <button type="button" disabled={loading || resending} onClick={() => { setStep("details"); setCode(""); lastAttemptedCode.current = ""; setError(""); setInfo(""); setSendFailed(false); }}
                className="inline-flex items-center gap-1 text-slate-500 hover:text-brand dark:text-slate-400">
                <Icon name="arrowLeft" className="h-4 w-4 shrink-0" /> Back
              </button>
              <button type="button" onClick={onResend} disabled={loading || resending} className="font-medium text-brand hover:underline disabled:opacity-50">
                {resending ? "Sending…" : "Resend code"}
              </button>
            </div>
          </form>
        )}

        <p className="mt-6 text-center text-sm text-slate-500 dark:text-slate-400">
          Already have an account?{" "}
          <Link to="/login" className="font-medium text-brand hover:underline">Sign in</Link>
        </p>
      </div>
    </div>
  );
}
