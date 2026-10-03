import { useState } from "react";
import { useNavigate, useLocation, Link } from "react-router-dom";
import { useAuth } from "../context/AuthContext.jsx";
import { errorMessage } from "../lib/apiClient.js";
import { ROLES } from "../utils/roles.js";
import Spinner from "../components/ui/Spinner.jsx";
import ThemeToggle from "../components/ui/ThemeToggle.jsx";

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
    <div className="flex min-h-screen">
      {/* Left: form card */}
      <div className="relative flex w-full items-center justify-center px-6 lg:w-1/2">
        <div className="absolute right-4 top-4">
          <ThemeToggle />
        </div>

        <div className="card w-full max-w-md">
          <div className="mb-6 flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-brand text-lg font-bold text-white">
              W
            </div>
            <div>
              <h1 className="text-xl font-semibold">Welcome to WCPMS</h1>
              <p className="text-sm text-slate-500 dark:text-slate-400">Sign in to your workspace</p>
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

          <form onSubmit={onSubmit} className="space-y-4">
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
              {loading ? <Spinner /> : "Sign in"}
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
      <div className="hidden bg-gradient-to-br from-brand to-brand-800 lg:flex lg:w-1/2 lg:flex-col
                      lg:items-center lg:justify-center lg:p-12 lg:text-white">
        <h2 className="max-w-md text-3xl font-bold leading-tight">
          Build smarter. <span className="text-gold">Deliver faster.</span>
        </h2>
        <p className="mt-4 max-w-md text-center text-brand-100/90">
          Centralised construction project management — bidding, budgets, workforce, materials,
          and payment certificates, all in one secure multi-tenant platform.
        </p>
      </div>
    </div>
  );
}
