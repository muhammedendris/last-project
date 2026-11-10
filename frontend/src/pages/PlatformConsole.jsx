import { NavLink, Route, Routes } from "react-router-dom";
import PlatformAdmin from "./PlatformAdmin.jsx";
import PlatformUsers from "./PlatformUsers.jsx";
import PlatformPlans from "./PlatformPlans.jsx";
import PlatformSubscriptions from "./PlatformSubscriptions.jsx";
import PlatformAudit from "./PlatformAudit.jsx";
import PlatformSystem from "./PlatformSystem.jsx";
import NotFound from "./NotFound.jsx";

const SECTIONS = [["", "Overview"], ["users", "Users"], ["plans", "Subscription tiers"], ["subscriptions", "Subscriptions"], ["audit", "Audit log"], ["system", "System status"]];

export default function PlatformConsole() {
  return <div className="space-y-6">
    <nav aria-label="Platform sections" className="flex gap-1 overflow-x-auto border-b border-slate-200 dark:border-slate-700">{SECTIONS.map(([path, label]) => <NavLink key={path} to={`/platform${path ? `/${path}` : ""}`} end className={({ isActive }) => `shrink-0 border-b-2 px-3 py-3 text-sm font-medium ${isActive ? "border-brand text-brand dark:border-blue-400 dark:text-blue-300" : "border-transparent text-slate-500 hover:text-brand dark:hover:text-blue-300"}`}>{label}</NavLink>)}</nav>
    <Routes><Route index element={<PlatformAdmin />} /><Route path="users" element={<PlatformUsers />} /><Route path="plans" element={<PlatformPlans />} /><Route path="subscriptions" element={<PlatformSubscriptions />} /><Route path="audit" element={<PlatformAudit />} /><Route path="system" element={<PlatformSystem />} /><Route path="*" element={<NotFound />} /></Routes>
  </div>;
}
