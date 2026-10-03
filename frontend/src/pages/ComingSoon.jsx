import { useLocation } from "react-router-dom";
import EmptyState from "../components/ui/EmptyState.jsx";

// Placeholder for documented modules whose dedicated screen is part of the
// roadmap. The backend API for these modules is fully implemented; the screen
// reuses the same hook+page pattern as Projects/Expenses.
export default function ComingSoon() {
  const { pathname } = useLocation();
  const name = pathname.replace("/", "").replace(/^\w/, (c) => c.toUpperCase());
  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">{name}</h1>
      <EmptyState
        title={`${name} screen — coming soon`}
        message="The REST API for this module is fully implemented and documented at /api/docs/. This screen follows the same hook + page pattern used by Projects and Expenses."
      />
    </div>
  );
}
