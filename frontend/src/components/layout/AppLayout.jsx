import { useEffect, useState } from "react";
import { Outlet, useLocation } from "react-router-dom";
import ErrorBoundary from "../ui/ErrorBoundary.jsx";
import Sidebar from "./Sidebar.jsx";
import Topbar from "./Topbar.jsx";

export default function AppLayout() {
  const location = useLocation();
  const [sidebarOpen, setSidebarOpen] = useState(false);

  useEffect(() => {
    const desktop = window.matchMedia("(min-width: 1024px)");
    const closeOnDesktop = () => {
      if (desktop.matches) setSidebarOpen(false);
    };
    desktop.addEventListener("change", closeOnDesktop);
    return () => desktop.removeEventListener("change", closeOnDesktop);
  }, []);

  useEffect(() => {
    if (!sidebarOpen) return;
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const closeOnEscape = (event) => {
      if (event.key === "Escape") setSidebarOpen(false);
    };
    document.addEventListener("keydown", closeOnEscape);
    return () => {
      document.body.style.overflow = previousOverflow;
      document.removeEventListener("keydown", closeOnEscape);
    };
  }, [sidebarOpen]);

  return (
    // Contain the navigation sheet while it slides in on phones and tablets.
    <div className="min-h-screen overflow-x-hidden">
      <a href="#main-content" className="sr-only fixed left-4 top-4 z-50 rounded-lg bg-white px-4 py-3 text-brand focus:not-sr-only">Skip to content</a>
      <Sidebar open={sidebarOpen} onNavigate={() => setSidebarOpen(false)} />
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-30 bg-slate-900/30 lg:hidden"
          onClick={() => setSidebarOpen(false)}
          aria-hidden
        />
      )}
      {/* Let wide tables scroll inside their panels. */}
      <div className="min-w-0 lg:pl-64">
        <Topbar sidebarOpen={sidebarOpen} onToggleSidebar={() => setSidebarOpen((v) => !v)} />
        <main id="main-content" tabIndex={-1} className="workspace-main mx-auto min-w-0 max-w-[1440px] px-4 py-6 outline-none sm:px-6 sm:py-8 lg:px-8 xl:px-10">
          <ErrorBoundary key={location.pathname}><Outlet /></ErrorBoundary>
        </main>
      </div>
    </div>
  );
}
