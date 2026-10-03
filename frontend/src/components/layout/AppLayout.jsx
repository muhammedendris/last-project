import { useState } from "react";
import { Outlet } from "react-router-dom";
import Sidebar from "./Sidebar.jsx";
import Topbar from "./Topbar.jsx";

export default function AppLayout() {
  const [sidebarOpen, setSidebarOpen] = useState(false);

  return (
    // `overflow-x-hidden` is the backstop: the off-canvas sidebar is translated
    // to -100% on mobile, which still contributes to the document's scroll
    // width, so without it every page can be panned ~256px to the left.
    <div className="min-h-screen overflow-x-hidden">
      <Sidebar open={sidebarOpen} onNavigate={() => setSidebarOpen(false)} />
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-20 bg-slate-900/30 md:hidden"
          onClick={() => setSidebarOpen(false)}
          aria-hidden
        />
      )}
      {/* `min-w-0` lets this column shrink below its content's intrinsic width.
          Without it a wide table inside a grid child forces the whole document
          to pan horizontally instead of the table scrolling inside its own
          `overflow-x-auto` box. */}
      <div className="min-w-0 md:pl-64">
        <Topbar onToggleSidebar={() => setSidebarOpen((v) => !v)} />
        <main className="mx-auto min-w-0 max-w-7xl px-4 py-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
