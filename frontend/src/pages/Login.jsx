import { useState } from "react";
import { useNavigate, useLocation, Link } from "react-router-dom";
import { useAuth } from "../context/AuthContext.jsx";
import { errorMessage } from "../lib/apiClient.js";
import { ROLES } from "../utils/roles.js";
import Spinner from "../components/ui/Spinner.jsx";
import ThemeToggle from "../components/ui/ThemeToggle.jsx";
import Icon from "../components/ui/Icon.jsx";

export default function Login() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const requested = location.state?.from?.pathname;

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function onSubmit(e) {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const signedIn = await login(email, password);
      // The Super Admin's home is the platform console; /dashboard aggregates
      // tenant project data they have no access to.
      const home = signedIn?.role === ROLES.SUPER_ADMIN ? "/platform" : "/dashboard";
      navigate(requested || home, { replace: true });
    } catch (err) {
      setError(errorMessage(err, "Invalid email or password."));
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="auth-surface flex min-h-screen">
      {/* Left: form card */}
      <div className="auth-page relative flex w-full min-w-0 items-center justify-center lg:w-1/2">
        <Link to="/" className="absolute left-5 top-6 inline-flex items-center gap-2 text-sm font-semibold text-slate-700 dark:text-slate-200"><span className="flex h-8 w-8 items-center justify-center rounded-lg bg-brand text-white">W<span className="text-gold">.</span></span> WCPMS</Link>
        <div className="absolute right-4 top-4">
          <ThemeToggle />
        </div>

        <div className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-6 shadow-card dark:border-slate-700 dark:bg-slate-800 sm:p-9">
          <div className="mb-8">
            <div className="eyebrow mb-3">Your construction workspace</div>
            <div>
              <h1 className="text-3xl font-semibold tracking-tight">Welcome back</h1>
              <p className="mt-2 text-sm text-slate-500 dark:text-slate-400">Sign in to keep your projects moving forward.</p>
            </div>
          </div>

          {location.state?.registered && (
            <div className="mb-4 rounded-lg bg-emerald-50 px-3 py-2 text-sm text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-300">
              Account created — please sign in to continue.
            </div>
          )}

          {location.state?.reset && (
            <div className="mb-4 rounded-lg bg-emerald-50 px-3 py-2 text-sm text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-300">
              Password updated — please sign in with your new password.
            </div>
          )}

          {error && (
            <div className="mb-4 rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700 dark:bg-rose-950/40 dark:text-rose-300">
              {error}
            </div>
          )}

          <form onSubmit={onSubmit} className="space-y-5">
            <div>
              <label className="label" htmlFor="email">Email</label>
              <input id="email" type="email" required className="input" value={email}
                onChange={(e) => setEmail(e.target.value)} placeholder="you@org.com" autoComplete="email" />
            </div>
            <div>
              <div className="flex items-center justify-between">
                <label className="label" htmlFor="password">Password</label>
                <Link to="/forgot-password" className="text-xs font-medium text-brand hover:underline">
                  Forgot password?
                </Link>
              </div>
              <input id="password" type="password" required className="input" value={password}
                onChange={(e) => setPassword(e.target.value)} placeholder="••••••••" autoComplete="current-password" />
            </div>
            <button type="submit" className="btn-primary w-full" disabled={loading}>
              {loading ? <Spinner /> : <>Sign in <Icon name="arrowRight" className="h-4 w-4" /></>}
            </button>
          </form>

          <p className="mt-6 text-center text-sm text-slate-500 dark:text-slate-400">
            New organisation?{" "}
            <Link to="/register" className="font-medium text-brand hover:underline">
              Create an account
            </Link>
          </p>
        </div>
      </div>

      {/* Right: brand panel */}
      <div className="auth-panel hidden lg:flex lg:w-1/2 lg:flex-col lg:justify-end lg:p-14 lg:text-white xl:p-20">
        <div className="max-w-lg">
          <div className="mb-5 inline-flex rounded-full border border-white/25 px-3 py-1.5 text-[11px] font-medium tracking-wide text-white">BUILT FOR THE WAY YOU BUILD</div>
          <h2 className="text-4xl font-semibold leading-tight xl:text-5xl">Every team.<br />Every milestone.<br /><span className="text-gold">One workspace.</span></h2>
          <p className="mt-6 max-w-md text-base leading-relaxed text-[#c0cde0]">Connect the office and the site. Bring your projects, people and budgets together, from the first bid to final handover.</p>
          <div className="mt-10 grid grid-cols-3 gap-4 border-t border-white/20 pt-6 text-xs text-white">
            <span className="flex items-center gap-2"><Icon name="building" className="h-4 w-4 text-gold" /> Clients</span>
            <span className="flex items-center gap-2"><Icon name="wrench" className="h-4 w-4 text-gold" /> Contractors</span>
            <span className="flex items-center gap-2"><Icon name="badgeCheck" className="h-4 w-4 text-gold" /> Consultants</span>
          </div>
        </div>
      </div>
    </div>
  );
}
