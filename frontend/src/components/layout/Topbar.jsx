import { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { useAuth } from "../../context/AuthContext.jsx";
import { api } from "../../lib/apiClient.js";
import { ROLE_LABELS, ROLES } from "../../utils/roles.js";
import { formatDate } from "../../utils/format.js";
import ThemeToggle from "../ui/ThemeToggle.jsx";
import Icon from "../ui/Icon.jsx";

const QUICK_CREATE = [
  { to: "/projects", label: "Project", icon: "building" },
  { to: "/expenses", label: "Expense", icon: "wallet" },
  { to: "/bidding", label: "Bid", icon: "document" },
  { to: "/materials", label: "Material", icon: "cube" },
  { to: "/workforce", label: "Worker", icon: "users" },
];

const LEVEL_DOT = { info: "bg-brand", warning: "bg-status-atrisk", critical: "bg-status-blocked" };

export default function Topbar({ onToggleSidebar }) {
  const { user, logout } = useAuth();
  const qc = useQueryClient();
  const [menu, setMenu] = useState(null); // "notif" | "create" | "user" | null
  // The Super Admin has no tenant workspace: quick-create targets and the
  // notification feed are both tenant-scoped, so neither applies to them.
  const isPlatformAdmin = user?.role === ROLES.SUPER_ADMIN;

  const { data: unread } = useQuery({
    enabled: !isPlatformAdmin,
    queryKey: ["notifications-unread"],
    queryFn: async () => (await api.get("/notifications/unread-count/")).data,
    refetchInterval: 60_000,
  });

  const { data: notifData, isLoading: notifLoading } = useQuery({
    queryKey: ["notifications-list"],
    queryFn: async () => (await api.get("/notifications/")).data,
    enabled: menu === "notif" && !isPlatformAdmin,
  });

  const invalidate = () => {
    qc.invalidateQueries({ queryKey: ["notifications-list"] });
    qc.invalidateQueries({ queryKey: ["notifications-unread"] });
  };
  const markRead = useMutation({
    mutationFn: async (id) => (await api.post(`/notifications/${id}/mark-read/`)).data,
    onSuccess: invalidate,
  });
  const markAllRead = useMutation({
    mutationFn: async () => (await api.post("/notifications/mark-all-read/")).data,
    onSuccess: invalidate,
  });

  const notifications = (notifData?.results || []).slice(0, 8);
  const toggle = (name) => setMenu((m) => (m === name ? null : name));

  return (
    <header className="sticky top-0 z-20 flex h-16 items-center justify-between gap-4 border-b
                       border-slate-200 bg-white/80 px-4 backdrop-blur dark:border-slate-700
                       dark:bg-slate-800/80">
      <div className="flex items-center gap-3">
        <button onClick={onToggleSidebar}
          className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-700 md:hidden"
          aria-label="Toggle navigation">
          <Icon name="menu" className="h-5 w-5" />
        </button>
        {!isPlatformAdmin && (
          <div className="hidden sm:block">
            <input className="input w-64" placeholder="Search projects, expenses…" aria-label="Global search" />
          </div>
        )}
      </div>

      {/* click-away overlay */}
      {menu && <div className="fixed inset-0 z-10" onClick={() => setMenu(null)} aria-hidden />}

      <div className="relative z-20 flex items-center gap-2 sm:gap-3">
        {/* Quick create — tenant workspaces only */}
        {!isPlatformAdmin && (
        <div className="relative">
          <button onClick={() => toggle("create")}
            className="inline-flex h-9 items-center gap-1 rounded-lg bg-brand px-3 text-sm font-medium text-white hover:bg-brand-700"
            aria-label="Quick create">
            <span className="text-base leading-none">+</span>
            <span className="hidden sm:inline">Create</span>
          </button>
          {menu === "create" && (
            <div className="fixed inset-x-4 top-[4.5rem] rounded-lg border border-slate-100 bg-white py-1 shadow-lg dark:border-slate-700 dark:bg-slate-800 sm:absolute sm:inset-x-auto sm:right-0 sm:top-auto sm:mt-2 sm:w-48">
              {QUICK_CREATE.map((q) => (
                <Link key={q.to} to={q.to} onClick={() => setMenu(null)}
                  className="flex items-center gap-2 px-3 py-2 text-sm text-slate-700 hover:bg-slate-50 dark:text-slate-200 dark:hover:bg-slate-700">
                  <Icon name={q.icon} className="h-4 w-4 text-slate-400" /> New {q.label}
                </Link>
              ))}
            </div>
          )}
        </div>
        )}

        <ThemeToggle />

        {/* Notifications — tenant-scoped, so not shown to the platform admin */}
        {!isPlatformAdmin && (
        <div className="relative">
          <button onClick={() => toggle("notif")}
            className="relative rounded-lg p-2 hover:bg-slate-100 dark:hover:bg-slate-700" aria-label="Notifications">
            <Icon name="bell" className="h-5 w-5 text-slate-500 dark:text-slate-300" />
            {unread?.unread > 0 && (
              <span className="absolute right-0 top-0 flex h-4 min-w-4 items-center justify-center rounded-full bg-status-blocked px-1 text-[10px] font-bold text-white">
                {unread.unread}
              </span>
            )}
          </button>
          {menu === "notif" && (
            // On a phone the panel is anchored to the viewport, not the bell: the
            // bell sits ~1rem from the right edge, so a 20rem dropdown hanging off
            // it would spill past the left edge. From `sm` up it hangs off the
            // button as usual.
            <div className="fixed inset-x-4 top-[4.5rem] rounded-lg border border-slate-100 bg-white shadow-lg dark:border-slate-700 dark:bg-slate-800 sm:absolute sm:inset-x-auto sm:right-0 sm:top-auto sm:mt-2 sm:w-80">
              <div className="flex items-center justify-between border-b border-slate-100 px-4 py-2 dark:border-slate-700">
                <span className="text-sm font-semibold">Notifications</span>
                {notifications.some((n) => !n.is_read) && (
                  <button onClick={() => markAllRead.mutate()} className="text-xs font-medium text-brand hover:underline">
                    Mark all read
                  </button>
                )}
              </div>
              <div className="max-h-96 overflow-y-auto">
                {notifLoading ? (
                  <div className="px-4 py-6 text-center text-sm text-slate-400">Loading…</div>
                ) : notifications.length === 0 ? (
                  <div className="px-4 py-6 text-center text-sm text-slate-400">You're all caught up.</div>
                ) : (
                  notifications.map((n) => (
                    <button key={n.id} onClick={() => !n.is_read && markRead.mutate(n.id)}
                      className={`flex w-full gap-2 border-b border-slate-50 px-4 py-3 text-left last:border-0 hover:bg-slate-50 dark:border-slate-700/50 dark:hover:bg-slate-700/40 ${n.is_read ? "opacity-60" : ""}`}>
                      <span className={`mt-1.5 h-2 w-2 flex-shrink-0 rounded-full ${LEVEL_DOT[n.level] || "bg-slate-300"}`} />
                      <span className="min-w-0">
                        <span className="block text-sm font-medium">{n.title}</span>
                        <span className="block truncate text-xs text-slate-500 dark:text-slate-400">{n.message}</span>
                        <span className="block text-[10px] text-slate-400">{formatDate(n.created_at)}</span>
                      </span>
                    </button>
                  ))
                )}
              </div>
            </div>
          )}
        </div>
        )}

        {/* User menu */}
        <div className="relative">
          <button onClick={() => toggle("user")}
            className="flex items-center gap-2 rounded-lg px-2 py-1 hover:bg-slate-100 dark:hover:bg-slate-700">
            <div className="flex h-8 w-8 items-center justify-center rounded-full bg-brand text-sm font-semibold text-white">
              {user?.full_name?.[0]?.toUpperCase() || "U"}
            </div>
            <div className="hidden text-left sm:block">
              <div className="text-sm font-medium leading-tight">{user?.full_name}</div>
              <div className="text-[11px] text-slate-400">{ROLE_LABELS[user?.role] || user?.role}</div>
            </div>
          </button>
          {menu === "user" && (
            <div className="absolute right-0 mt-2 w-48 rounded-lg border border-slate-100 bg-white py-1 shadow-lg dark:border-slate-700 dark:bg-slate-800">
              <div className="border-b border-slate-100 px-3 py-2 dark:border-slate-700">
                {/* Repeated here because the bar hides it below `sm`. */}
                <div className="truncate text-sm font-medium sm:hidden">{user?.full_name}</div>
                <div className="truncate text-[11px] text-slate-400 sm:hidden">
                  {ROLE_LABELS[user?.role] || user?.role}
                </div>
                <div className="truncate text-xs text-slate-400">{user?.tenant_name || "Platform"}</div>
              </div>
              <button onClick={logout}
                className="block w-full px-3 py-2 text-left text-sm text-slate-700 hover:bg-slate-50 dark:text-slate-200 dark:hover:bg-slate-700">
                Sign out
              </button>
            </div>
          )}
        </div>
      </div>
    </header>
  );
}
