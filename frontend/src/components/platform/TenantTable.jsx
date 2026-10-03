import { formatCurrency, formatDate, formatNumber } from "../../utils/format.js";
import ActionMenu from "../ui/ActionMenu.jsx";
import TenantStatusBadge from "../ui/TenantStatusBadge.jsx";

const TYPE_TONES = {
  client: "bg-brand-50 text-brand dark:bg-brand/20 dark:text-brand-100",
  contractor: "bg-indigo-50 text-indigo-700 dark:bg-indigo-500/15 dark:text-indigo-300",
  consultant: "bg-teal-50 text-teal-700 dark:bg-teal-500/15 dark:text-teal-300",
};

function TypeChip({ type, label }) {
  return (
    <span className={`inline-flex rounded px-2 py-0.5 text-[11px] font-medium ${TYPE_TONES[type] || TYPE_TONES.client}`}>
      {label || type}
    </span>
  );
}

/**
 * The platform tenant directory.
 *
 * Deliberately shows *counts* per tenant, not their records — the platform
 * admin needs to see how much a workspace is used, not what is inside it.
 */
export default function TenantTable({
  tenants = [],
  onSuspend,
  onActivate,
  onAssignPlan,
  onEdit,
  onViewUsage,
  busyId,
}) {
  return (
    <div className="card overflow-x-auto p-0">
      <table className="min-w-full text-sm">
        <thead className="border-b border-slate-100 text-left text-slate-500 dark:border-slate-700">
          <tr>
            <th scope="col" className="px-4 py-3">Organisation</th>
            <th scope="col" className="px-4 py-3">Type</th>
            <th scope="col" className="px-4 py-3">Plan</th>
            <th scope="col" className="px-4 py-3">Status</th>
            <th scope="col" className="px-4 py-3 text-right">Users</th>
            <th scope="col" className="px-4 py-3 text-right">Projects</th>
            <th scope="col" className="px-4 py-3">Joined</th>
            <th scope="col" className="px-4 py-3">
              <span className="sr-only">Actions</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {tenants.map((t) => (
            <tr
              key={t.id}
              className={`border-b border-slate-50 last:border-0 hover:bg-slate-50
                          dark:border-slate-700/50 dark:hover:bg-slate-700/30 ${
                            t.is_active ? "" : "opacity-70"
                          }`}
            >
              <td className="px-4 py-3">
                <div className="font-medium">{t.name}</div>
                <div className="text-xs text-slate-400">{t.contact_email || t.slug}</div>
              </td>
              <td className="px-4 py-3">
                <TypeChip type={t.tenant_type} label={t.tenant_type_display} />
              </td>
              <td className="px-4 py-3">
                <div className="font-medium">{t.plan_name || "—"}</div>
                {t.price_monthly != null && Number(t.price_monthly) > 0 && (
                  <div className="text-xs text-slate-400">
                    {formatCurrency(t.price_monthly)}/mo
                  </div>
                )}
              </td>
              <td className="px-4 py-3">
                <TenantStatusBadge status={t.status} />
                {t.status === "past_due" && t.current_period_end && (
                  <div className="mt-0.5 text-[11px] text-slate-400">
                    since {formatDate(t.current_period_end)}
                  </div>
                )}
              </td>
              <td className="px-4 py-3 text-right tabular-nums">{formatNumber(t.user_count)}</td>
              <td className="px-4 py-3 text-right tabular-nums">{formatNumber(t.project_count)}</td>
              <td className="px-4 py-3 text-slate-500">{formatDate(t.created_at)}</td>
              <td className="px-4 py-3 text-right">
                <ActionMenu
                  label={`Actions for ${t.name}`}
                  items={[
                    { label: "Edit details", icon: "wrench", onSelect: () => onEdit?.(t) },
                    { label: "Change plan", icon: "card", onSelect: () => onAssignPlan?.(t) },
                    { label: "View usage", icon: "chart", onSelect: () => onViewUsage?.(t) },
                    t.is_active
                      ? {
                          label: "Suspend tenant",
                          icon: "close",
                          danger: true,
                          disabled: busyId === t.id,
                          onSelect: () => onSuspend?.(t),
                        }
                      : {
                          label: "Reactivate tenant",
                          icon: "check",
                          disabled: busyId === t.id,
                          onSelect: () => onActivate?.(t),
                        },
                  ]}
                />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
