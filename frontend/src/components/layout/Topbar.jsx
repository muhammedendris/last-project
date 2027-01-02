import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { useAuth } from "../../context/AuthContext.jsx";
import { api } from "../../lib/apiClient.js";
import { ROLE_LABELS, ROLES } from "../../utils/roles.js";
import { formatDate } from "../../utils/format.js";
import ThemeToggle from "../ui/ThemeToggle.jsx";
import Icon from "../ui/Icon.jsx";
import WorkspaceSearch from "./WorkspaceSearch.jsx";
import { getNavigation } from "./navigation.js";

const QUICK_CREATE = [
  { to: "/projects", label: "Project", icon: "building" },
  { to: "/expenses", label: "Expense", icon: "wallet" },
  { to: "/bidding", label: "Bid", icon: "document" },
  { to: "/materials", label: "Material", icon: "cube" },
  { to: "/workforce", label: "Worker", icon: "users" },
];

const LEVEL_DOT = { info: "bg-brand", warning: "bg-status-atrisk", critical: "bg-status-blocked" };

export default function Topbar({ onToggleSidebar, sidebarOpen }) {
  const { user, logout } = useAuth();
  const qc = useQueryClient();
  const [menu, setMenu] = useState(null); // "notif" | "create" | "user" | null
  // The Super Admin has no tenant workspace: quick-create targets and the
  // notification feed are both tenant-scoped, so neither applies to them.
  const isPlatformAdmin = user?.role === ROLES.SUPER_ADMIN;
  const location = useLocation();
  const navigate = useNavigate();
  const navigation = getNavigation(user);
  const currentPage = navigation.find((item) => location.pathname === item.to || (!item.end && location.pathname.startsWith(`${item.to}/`)));
  // Quick-create targets only for modules this role's sidebar actually offers.
  const quickCreate = QUICK_CREATE.filter((item) => navigation.some((nav) => nav.to === item.to));

  useEffect(() => {
    const closeOnEscape = (event) => { if (event.key === "Escape") setMenu(null); };
    document.addEventListener("keydown", closeOnEscape);
    return () => document.removeEventListener("keydown", closeOnEscape);
  }, []);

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
    <header className="sticky top-0 z-20 flex h-[76px] min-w-0 items-center justify-between gap-1 border-b
                       border-slate-200/80 bg-white/90 px-3 backdrop-blur-xl dark:border-slate-700
                       dark:bg-slate-800/90 sm:gap-3 sm:px-6 lg:px-8 xl:px-10">
      <div className="flex min-w-0 flex-1 items-center gap-2 sm:gap-3">
        <button onClick={onToggleSidebar}
          className="flex h-11 w-11 shrink-0 items-center justify-center rounded-lg text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-700 lg:hidden"
          aria-label="Toggle navigation" aria-expanded={sidebarOpen} aria-controls="workspace-navigation">
          <Icon name="menu" className="h-5 w-5" />
        </button>
        <div className="hidden min-w-0 items-center gap-2 text-xs sm:flex">
          <span className="hidden text-slate-400 lg:inline">{isPlatformAdmin ? "Administration" : "Workspace"}</span>
          <Icon name="chevronRight" className="hidden h-3 w-3 text-slate-300 lg:block" />
          <span className="truncate font-semibold text-slate-700 dark:text-slate-200">{currentPage?.label || "Workspace"}</span>
        </div>
      </div>

      {/* click-away overlay */}
      {menu && createPortal(
        <div className="fixed inset-0 z-10" onClick={() => setMenu(null)} aria-hidden />, document.body
      )}

      <div className="relative z-20 flex shrink-0 items-center gap-1 sm:gap-2">
        <WorkspaceSearch />
        {/* Quick create — tenant workspaces only */}
        {!isPlatformAdmin && quickCreate.length > 0 && (
        <div className="relative">
          <button onClick={() => toggle("create")}
            className="inline-flex h-11 min-w-11 items-center justify-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 text-sm font-semibold text-slate-700 hover:bg-slate-50 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
            aria-label="Quick create" aria-expanded={menu === "create"}>
            <Icon name="plus" className="h-4 w-4" />
            <span className="hidden sm:inline">Create</span>
          </button>
          {menu === "create" && (
            <div className="topbar-panel fixed inset-x-4 top-[5.25rem] rounded-lg border border-slate-100 bg-white py-1 shadow-lg dark:border-slate-700 dark:bg-slate-800 sm:absolute sm:inset-x-auto sm:right-0 sm:top-auto sm:mt-2 sm:w-48">
              {quickCreate.map((q) => (
                <Link key={q.to} to={q.to} onClick={() => setMenu(null)}
                  className="flex min-h-11 items-center gap-2 px-3 py-2 text-sm text-slate-700 hover:bg-slate-50 dark:text-slate-200 dark:hover:bg-slate-700">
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
            className="relative flex h-11 w-11 items-center justify-center rounded-lg hover:bg-slate-100 dark:hover:bg-slate-700" aria-label="Notifications">
            <Icon name="bell" className="h-5 w-5 text-slate-500 dark:text-slate-300" />
            {unread?.unread > 0 && (
              <span className="absolute right-0 top-0 flex h-4 min-w-4 items-center justify-center rounded-full bg-status-blocked px-1 text-[10px] font-bold text-white">
                {unread.unread}
              </span>
            )}
          </button>
          {menu === "notif" && (
            // Phone panels fill the available width; larger screens anchor to the bell.
            <div className="topbar-panel fixed inset-x-4 top-[5.25rem] rounded-lg border border-slate-100 bg-white shadow-lg dark:border-slate-700 dark:bg-slate-800 sm:absolute sm:inset-x-auto sm:right-0 sm:top-auto sm:mt-2 sm:w-80">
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
                    <button key={n.id} onClick={() => { if (!n.is_read) markRead.mutate(n.id); if (n.link?.startsWith("/") && !n.link.startsWith("//")) { setMenu(null); navigate(n.link); } }}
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
            className="flex min-h-11 items-center gap-2 rounded-lg px-1 py-1 hover:bg-slate-100 dark:hover:bg-slate-700 sm:px-2"
            aria-label="Account menu" aria-expanded={menu === "user"}>
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-brand-50 text-sm font-semibold text-brand ring-1 ring-brand/10 dark:bg-slate-700 dark:text-blue-200">
              {user?.avatar ? <img src={user.avatar} alt="" className="h-9 w-9 rounded-xl object-cover" /> : user?.full_name?.[0]?.toUpperCase() || "U"}
            </div>
            <div className="hidden max-w-32 text-left md:block xl:max-w-48">
              <div className="truncate text-sm font-medium leading-tight">{user?.full_name}</div>
              <div className="truncate text-[11px] text-slate-400">{ROLE_LABELS[user?.role] || user?.role}</div>
            </div>
          </button>
          {menu === "user" && (
            <div className="topbar-panel absolute right-0 mt-2 w-48 max-w-[calc(100vw-2rem)] rounded-lg border border-slate-100 bg-white py-1 shadow-lg dark:border-slate-700 dark:bg-slate-800">
              <div className="border-b border-slate-100 px-3 py-2 dark:border-slate-700">
                {/* Repeat the account details when the bar only shows the avatar. */}
                <div className="truncate text-sm font-medium md:hidden">{user?.full_name}</div>
                <div className="truncate text-[11px] text-slate-400 md:hidden">
                  {ROLE_LABELS[user?.role] || user?.role}
                </div>
                <div className="truncate text-xs text-slate-400">{user?.tenant_name || "Platform"}</div>
              </div>
              <Link to="/profile" onClick={() => setMenu(null)} className="block px-3 py-2 text-sm hover:bg-slate-50 dark:hover:bg-slate-700">Your profile</Link>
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
