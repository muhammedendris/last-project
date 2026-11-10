import { useState } from "react";
import ConsultantDirectory from "../components/consultants/ConsultantDirectory.jsx";
import AssignConsultantModal from "../components/projects/AssignConsultantModal.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { hasRole, ROLES } from "../utils/roles.js";

const ASSIGN_ROLES = [ROLES.CLIENT_ADMIN, ROLES.PROCUREMENT_MANAGER];

export default function Consultants() {
  const { user } = useAuth();
  const [selected, setSelected] = useState(null);
  const canAssign = hasRole(user, ASSIGN_ROLES);

  return (
    <div className="space-y-6">
      <div className="page-header">
        <div>
          <h1 className="text-2xl font-semibold">Consultant Directory</h1>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Compare consultant profiles by expertise, experience and rating.
          </p>
        </div>
      </div>

      {!canAssign && (
        <div className="rounded-lg border border-sky-200 bg-sky-50 px-4 py-3 text-sm text-sky-800 dark:border-sky-900 dark:bg-sky-950/30 dark:text-sky-300">
          You can browse consultant profiles. A Client Admin or Procurement Manager can make assignments.
        </div>
      )}

      <ConsultantDirectory onSelect={canAssign ? setSelected : undefined} />

      {selected && (
        <AssignConsultantModal open consultant={selected} onClose={() => setSelected(null)} />
      )}
    </div>
  );
}
