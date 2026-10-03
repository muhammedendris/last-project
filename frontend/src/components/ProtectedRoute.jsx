import { Navigate, useLocation } from "react-router-dom";
import { useAuth } from "../context/AuthContext.jsx";
import { hasRole } from "../utils/roles.js";
import Spinner from "./ui/Spinner.jsx";

// Guards a route: requires authentication, optionally a set of roles.
export default function ProtectedRoute({ children, roles }) {
  const { user, loading } = useAuth();
  const location = useLocation();

  if (loading) {
    return (
      <div className="flex h-screen items-center justify-center text-brand">
        <Spinner className="h-8 w-8" />
      </div>
    );
  }

  if (!user) {
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  if (roles && !hasRole(user, roles)) {
    return (
      <div className="flex h-screen flex-col items-center justify-center gap-2">
        <h1 className="text-2xl font-semibold">403 — Access denied</h1>
        <p className="text-slate-500">Your role does not have access to this page.</p>
      </div>
    );
  }

  return children;
}
