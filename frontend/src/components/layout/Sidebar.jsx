import { NavLink } from "react-router-dom";
import { useAuth } from "../../context/AuthContext.jsx";
import { ROLES } from "../../utils/roles.js";
import Icon from "../ui/Icon.jsx";

// Primary navigation for a tenant user's workspace.
const NAV = [
  { to: "/dashboard", label: "Dashboard", icon: "dashboard", end: true },
  { to: "/projects", label: "Projects", icon: "building" },
  { to: "/expenses", label: "Expenses", icon: "wallet" },
  { to: "/bidding", label: "Bidding", icon: "document" },
  { to: "/payments", label: "Payment Certificates", icon: "badgeCheck" },
  { to: "/workforce", label: "Workforce", icon: "users" },
  { to: "/materials", label: "Materials", icon: "cube" },
  { to: "/documents", label: "Documents", icon: "folder" },
  { to: "/reports", label: "Reports", icon: "chart" },
  { to: "/billing", label: "Billing", icon: "card" },
  { to: "/users", label: "Users", icon: "user" },
];

// The Super Admin administers the platform, not projects — the tenant-data
// pages above would 403 for them (see permissions.DenyTenantBusinessData), so
// they get their own navigation rather than links into dead ends.
const PLATFORM_NAV = [
  { to: "/platform", label: "Platform", icon: "dashboard", end: true },
];

export default function Sidebar({ open, onNavigate }) {
  const { user } = useAuth();
  const isPlatformAdmin = user?.role === ROLES.SUPER_ADMIN;
  const items = isPlatformAdmin ? PLATFORM_NAV : NAV;

  return (
    <aside
      className={`fixed inset-y-0 left-0 z-30 w-64 transform border-r border-slate-200 bg-white
                  transition-transform duration-200 ease-in-out dark:border-slate-700
                  dark:bg-slate-800 md:translate-x-0 ${open ? "translate-x-0" : "-translate-x-full"}`}
    >
      <div className="flex h-16 items-center gap-2 border-b border-slate-100 px-5 dark:border-slate-700">
        <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-brand text-white font-bold">
          W
        </div>
        <div>
          <div className="text-sm font-semibold leading-tight">WCPMS</div>
          <div className="text-[11px] text-slate-400">
            {isPlatformAdmin ? "Platform administration" : "Build smarter. Deliver faster."}
          </div>
        </div>
      </div>

      <nav className="flex flex-col gap-1 p-3">
        {items.map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            end={item.end}
            onClick={onNavigate}
            className={({ isActive }) =>
              `flex items-center justify-between rounded-lg px-3 py-2 text-sm font-medium
               transition-colors ${
                 isActive
                   ? "bg-brand-50 text-brand dark:bg-slate-700"
                   : "text-slate-600 hover:bg-slate-50 dark:text-slate-300 dark:hover:bg-slate-700"
               }`
            }
          >
            <span className="flex items-center gap-3">
              <Icon name={item.icon} className="h-5 w-5" />
              {item.label}
            </span>
            {item.soon && (
              <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] text-slate-400 dark:bg-slate-600">
                soon
              </span>
            )}
          </NavLink>
        ))}
      </nav>
    </aside>
  );
}
