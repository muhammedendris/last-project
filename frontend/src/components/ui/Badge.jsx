import { statusTone } from "../../utils/format.js";

// Status pill coloured by semantic tone (healthy / at-risk / blocked).
export default function Badge({ status, label }) {
  return (
    <span
      className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ${statusTone(
        status
      )}`}
    >
      {label || status}
    </span>
  );
}
