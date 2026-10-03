// Status pill for a tenant's platform state. Separate from the generic Badge
// because tenant states are their own vocabulary (suspension + billing health),
// not project statuses, and each needs its own tone.
const TONES = {
  active: "bg-emerald-100 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300",
  trialing: "bg-sky-100 text-sky-700 dark:bg-sky-500/15 dark:text-sky-300",
  past_due: "bg-amber-100 text-amber-700 dark:bg-amber-500/15 dark:text-amber-300",
  suspended: "bg-rose-100 text-rose-700 dark:bg-rose-500/15 dark:text-rose-300",
  canceled: "bg-slate-100 text-slate-600 dark:bg-slate-700 dark:text-slate-300",
};

const LABELS = {
  active: "Active",
  trialing: "Trialing",
  past_due: "Past due",
  suspended: "Suspended",
  canceled: "Canceled",
};

export default function TenantStatusBadge({ status, label }) {
  const tone = TONES[status] || TONES.canceled;
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium ${tone}`}>
      <span className="h-1.5 w-1.5 rounded-full bg-current opacity-70" aria-hidden />
      {label || LABELS[status] || status}
    </span>
  );
}
