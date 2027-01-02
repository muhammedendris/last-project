import { useEffect, useRef, useState } from "react";
import { useNavigate, Link } from "react-router-dom";
import { api, errorMessage } from "../lib/apiClient.js";
import Spinner from "../components/ui/Spinner.jsx";
import OtpInput from "../components/ui/OtpInput.jsx";
import ThemeToggle from "../components/ui/ThemeToggle.jsx";
import Icon from "../components/ui/Icon.jsx";

export default function ForgotPassword() {
  const navigate = useNavigate();
  const [step, setStep] = useState("email"); // "email" | "reset"
  const [email, setEmail] = useState("");
  const [code, setCode] = useState("");
  const [password, setPassword] = useState("");
  const [passwordConfirm, setPasswordConfirm] = useState("");
  const [error, setError] = useState("");
  const [info, setInfo] = useState("");
  const [sendFailed, setSendFailed] = useState(false);
  const [loading, setLoading] = useState(false);
  const [resending, setResending] = useState(false);
  const lastAttemptedCode = useRef("");

  // Mirrors Register.jsx: `delivered:false` means the mail never left the
  // server. The code itself only ever reaches the user by email.
  const deliveryFailed = (data) => data?.delivered === false;

  async function onSubmitEmail(e) {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const { data } = await api.post("/auth/password-reset/", { email });
      const failed = deliveryFailed(data);
      setInfo(failed ? "" : `If an account exists for ${email}, a 6-digit code is on its way. Check your inbox or spam folder.`);
      setSendFailed(failed);
      setStep("reset");
    } catch (err) {
      setError(errorMessage(err, "Couldn't start the reset. Please try again."));
    } finally {
      setLoading(false);
    }
  }

  async function onSubmitReset(e) {
    if (e) e.preventDefault();
    if (loading) return;
    setError("");
    if (password !== passwordConfirm) {
      setError("Passwords do not match.");
      return;
    }
    if (password.length < 8) {
      setError("New password must be at least 8 characters.");
      return;
    }
    setLoading(true);
    try {
      await api.post("/auth/password-reset/confirm/", {
        email,
        code,
        new_password: password,
        new_password_confirm: passwordConfirm,
      });
      // Password changed → send the user to sign in with a success banner.
      navigate("/login", { replace: true, state: { reset: true } });
    } catch (err) {
      setError(errorMessage(err, "That code is incorrect or has expired."));
    } finally {
      setLoading(false);
    }
  }

  // Auto-submit once the 6-digit code is complete and the new password is valid
  // (no Reset button to press).
  useEffect(() => {
    if (step !== "reset" || code.length < 6 || loading || resending) return;
    if (password.length < 8 || password !== passwordConfirm) return;
    if (lastAttemptedCode.current === code) return;
    lastAttemptedCode.current = code;
    onSubmitReset();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [code, password, passwordConfirm, step, loading, resending]);

  async function onResend() {
    if (resending) return;
    setError("");
    setInfo("");
    setResending(true);
    try {
      const { data } = await api.post("/auth/password-reset/resend/", { email });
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
    <div className="auth-page relative flex items-center justify-center">
      <div className="absolute right-4 top-4">
        <ThemeToggle />
      </div>

      <div className="card w-full max-w-md">
        <div className="mb-6 flex items-center gap-3">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-brand text-lg font-bold text-white">
            W
          </div>
          <div>
            <h1 className="text-xl font-semibold">
              {step === "email" ? "Reset your password" : "Choose a new password"}
            </h1>
            <p className="text-sm text-slate-500 dark:text-slate-400">
              {step === "email"
                ? "We'll email you a verification code."
                : "Enter the code we emailed you and set a new password."}
            </p>
          </div>
        </div>

        {error && (
          <div className="mb-4 rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700 dark:bg-rose-950/40 dark:text-rose-300">
            {error}
          </div>
        )}

        {step === "email" && (
          <form onSubmit={onSubmitEmail} className="space-y-4">
            <div>
              <label className="label" htmlFor="email">Email</label>
              <input id="email" type="email" required className="input" value={email}
                onChange={(e) => setEmail(e.target.value)} placeholder="you@org.com" autoComplete="email" />
            </div>
            <button type="submit" className="btn-primary w-full" disabled={loading}>
              {loading ? <Spinner /> : "Send reset code"}
            </button>
          </form>
        )}

        {step === "reset" && (
          <form onSubmit={onSubmitReset} className="space-y-4" noValidate>
            {info && <p className="text-sm text-slate-500 dark:text-slate-400">{info}</p>}

            {sendFailed && (
              <div role="alert" className="rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-800 dark:bg-amber-950/40 dark:text-amber-300">
                We couldn't send your reset email. Try “Resend code”. If this
                continues, contact support so we can check the email service.
              </div>
            )}

            <div>
              <label className="label" htmlFor="new-password">New password</label>
              <input id="new-password" type="password" required minLength={8} className="input" value={password}
                onChange={(e) => setPassword(e.target.value)} placeholder="••••••••" autoComplete="new-password" />
            </div>
            <div>
              <label className="label" htmlFor="confirm-password">Confirm new password</label>
              <input id="confirm-password" type="password" required minLength={8} className="input" value={passwordConfirm}
                onChange={(e) => setPasswordConfirm(e.target.value)} placeholder="••••••••" autoComplete="new-password" />
            </div>

            <div>
              <span className="label">Verification code</span>
              <OtpInput value={code} onChange={setCode} disabled={loading} />
            </div>

            <div className="min-h-10 text-center text-sm" role="status" aria-live="polite">
              {loading ? (
                <span className="inline-flex items-center gap-2 text-slate-500 dark:text-slate-400">
                  <Spinner /> Resetting your password...
                </span>
              ) : error ? null : code.length === 6 && (password.length < 8 || password !== passwordConfirm) ? (
                <span className="text-amber-700 dark:text-amber-400">
                  Make sure your new password is at least 8 characters and both fields match.
                </span>
              ) : (
                <span className="text-slate-400">
                  Set your new password, then enter the 6-digit code — it resets automatically.
                </span>
              )}
            </div>

            <div className="flex items-center justify-between text-sm">
              <button type="button" disabled={loading || resending} onClick={() => { setStep("email"); setCode(""); lastAttemptedCode.current = ""; setError(""); setInfo(""); setSendFailed(false); }}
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
          Remembered it?{" "}
          <Link to="/login" className="font-medium text-brand hover:underline">Sign in</Link>
        </p>
      </div>
    </div>
  );
}
