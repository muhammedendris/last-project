import { Link } from "react-router-dom";
import Icon from "../components/ui/Icon.jsx";

export default function NotFound() {
  return (
    <div className="flex h-screen flex-col items-center justify-center gap-3 text-center">
      <div className="flex h-16 w-16 items-center justify-center rounded-2xl bg-brand-50 text-brand dark:bg-slate-800 dark:text-gold">
        <Icon name="wrench" className="h-8 w-8" strokeWidth={1.5} />
      </div>
      <h1 className="text-2xl font-semibold">404 — Page not found</h1>
      <p className="text-slate-500">The page you are looking for does not exist.</p>
      <Link to="/dashboard" className="btn-primary mt-2">Back to dashboard</Link>
    </div>
  );
}
