import Icon from "../ui/Icon.jsx";

// Audit actions mapped to an icon + tone, so the feed can be scanned by shape
// rather than read line by line.
const ACTION_STYLE = {
  create: { icon: "sparkles", tone: "text-emerald-600 bg-emerald-100 dark:bg-emerald-500/15" },
  update: { icon: "wrench", tone: "text-sky-600 bg-sky-100 dark:bg-sky-500/15" },
  delete: { icon: "close", tone: "text-rose-600 bg-rose-100 dark:bg-rose-500/15" },
  suspend: { icon: "close", tone: "text-rose-600 bg-rose-100 dark:bg-rose-500/15" },
  activate: { icon: "check", tone: "text-emerald-600 bg-emerald-100 dark:bg-emerald-500/15" },
  login: { icon: "user", tone: "text-slate-500 bg-slate-100 dark:bg-slate-700" },
  logout: { icon: "user", tone: "text-slate-500 bg-slate-100 dark:bg-slate-700" },
  approve: { icon: "badgeCheck", tone: "text-emerald-600 bg-emerald-100 dark:bg-emerald-500/15" },
  reject: { icon: "close", tone: "text-rose-600 bg-rose-100 dark:bg-rose-500/15" },
  submit: { icon: "document", tone: "text-sky-600 bg-sky-100 dark:bg-sky-500/15" },
  transition: { icon: "chart", tone: "text-indigo-600 bg-indigo-100 dark:bg-indigo-500/15" },
  role_change: { icon: "users", tone: "text-amber-600 bg-amber-100 dark:bg-amber-500/15" },
};

const FALLBACK = { icon: "document", tone: "text-slate-500 bg-slate-100 dark:bg-slate-700" };

/** Relative time — "4m ago" reads better than a timestamp in a live feed. */
function relativeTime(value) {
  if (!value) return "";
  const then = new Date(value).getTime();
  if (Number.isNaN(then)) return "";
  const seconds = Math.max(0, Math.floor((Date.now() - then) / 1000));
  if (seconds < 60) return "just now";
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  const days = Math.floor(hours / 24);
  if (days < 30) return `${days}d ago`;
  return new Date(value).toLocaleDateString("en-GB", { day: "2-digit", month: "short" });
}

export default function ActivityFeed({ entries = [], loading = false }) {
  if (loading) {
    return <p className="py-8 text-center text-sm text-slate-400">Loading activity…</p>;
  }
  if (entries.length === 0) {
    return <p className="py-8 text-center text-sm text-slate-400">No platform activity yet.</p>;
  }

  return (
    <ol className="space-y-1">
      {entries.map((e) => {
        const style = ACTION_STYLE[e.action] || FALLBACK;
        return (
          <li key={e.id} className="flex gap-3 rounded-lg px-1 py-2 hover:bg-slate-50 dark:hover:bg-slate-700/40">
            <span className={`mt-0.5 flex h-7 w-7 flex-shrink-0 items-center justify-center rounded-full ${style.tone}`}>
              <Icon name={style.icon} className="h-3.5 w-3.5" />
            </span>
            <div className="min-w-0 flex-1">
              <p className="text-sm">
                <span className="font-medium">{e.actor_name || "System"}</span>{" "}
                <span className="text-slate-500 dark:text-slate-400">
                  {e.action_display?.toLowerCase() || e.action}
                </span>{" "}
                <span className="font-medium">{e.entity}</span>
                {e.entity_id ? (
                  <span className="text-slate-400"> #{e.entity_id}</span>
                ) : null}
              </p>
              <p className="truncate text-xs text-slate-400">
                {e.tenant_name}
                {e.details?.name ? ` · ${e.details.name}` : ""}
                {e.ip_address ? ` · ${e.ip_address}` : ""}
              </p>
            </div>
            <time
              className="flex-shrink-0 text-xs text-slate-400"
              dateTime={e.created_at}
              title={new Date(e.created_at).toLocaleString("en-GB")}
            >
              {relativeTime(e.created_at)}
            </time>
          </li>
        );
      })}
    </ol>
  );
}
