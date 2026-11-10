import { Fragment } from "react";
import { Link, NavLink } from "react-router-dom";
import { useAuth } from "../../context/AuthContext.jsx";
import { ROLES } from "../../utils/roles.js";
import { getNavigation } from "./navigation.js";
import Icon from "../ui/Icon.jsx";

export default function Sidebar({ open, onNavigate }) {
  const { user } = useAuth();
  const isPlatformAdmin = user?.role === ROLES.SUPER_ADMIN;
  const items = getNavigation(user);

  return (
    <aside id="workspace-navigation" aria-label="Workspace navigation"
      className={`workspace-sidebar fixed inset-y-0 left-0 z-40 flex w-64 max-w-[calc(100vw-3rem)] flex-col transform transition-transform duration-200 lg:visible lg:translate-x-0 ${open ? "visible translate-x-0" : "invisible -translate-x-full"}`}>
      <div className="flex h-[76px] shrink-0 items-center gap-3 border-b border-white/10 px-5">
        <Link to={isPlatformAdmin ? "/platform" : "/dashboard"} onClick={onNavigate} className="flex items-center gap-3" aria-label="WCPMS home">
          <span className="flex h-10 w-10 items-center justify-center rounded-xl border border-white/15 bg-white/10 text-xl font-bold text-white">W<span className="text-gold">.</span></span>
          <span>
            <span className="block text-base font-bold tracking-wide text-white">WCPMS</span>
            <span className="block text-[9px] tracking-wide text-[#93a5c1]">CONSTRUCTION WORKSPACE</span>
          </span>
        </Link>
        <button type="button" onClick={onNavigate} aria-label="Close navigation"
          className="ml-auto flex h-11 w-8 shrink-0 items-center justify-center rounded-lg text-white hover:bg-white/10 lg:hidden">
          <Icon name="close" />
        </button>
      </div>

      <nav className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-3 py-3">
        {items.map((item, index) => (
          <Fragment key={item.to}>
            {item.group !== items[index - 1]?.group && <div className="workspace-group-label">{item.group}</div>}
            <NavLink to={item.to} end={item.end} onClick={onNavigate}
              className={({ isActive }) => `workspace-nav-link ${isActive ? "is-active" : ""}`}>
              <Icon name={item.icon} className="h-[18px] w-[18px] shrink-0" />
              <span>{item.label}</span>
            </NavLink>
          </Fragment>
        ))}
      </nav>

      <div className="shrink-0 border-t border-white/10 p-4 pb-[max(1rem,env(safe-area-inset-bottom))]">
        <div className="flex items-center gap-3 rounded-xl border border-white/10 bg-white/5 px-3 py-3">
          <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-white/10 text-gold"><Icon name="building" className="h-4 w-4" /></span>
          <div className="min-w-0">
            <div className="truncate text-xs font-semibold text-white">{user?.tenant_name || (isPlatformAdmin ? "Platform administration" : "Your organisation")}</div>
            <div className="mt-0.5 text-[10px] text-[#a8b6ce]">{isPlatformAdmin ? "Platform workspace" : "Team workspace"}</div>
          </div>
        </div>
      </div>
    </aside>
  );
}
