import { statusTone } from "../../utils/format.js";

// Status pill coloured by semantic tone (healthy / at-risk / blocked).
export default function Badge({ status, label }) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px] font-medium ${statusTone(
        status
      )}`}
    >
      <span className="h-1.5 w-1.5 shrink-0 rounded-full bg-current opacity-70" aria-hidden="true" />
      {label || status}
    </span>
  );
}
