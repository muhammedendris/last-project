// Right-hand side-drawer modal (desktop) / full-screen sheet (mobile),
// used for create/edit forms per SRS §4.10 (project creation form).
export default function Drawer({ open, onClose, title, children }) {
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-40 flex justify-end">
      <div
        className="absolute inset-0 bg-slate-900/40 backdrop-blur-sm"
        onClick={onClose}
        aria-hidden
      />
      <div className="relative z-50 flex h-full w-full max-w-md flex-col bg-white shadow-xl
                      dark:bg-slate-800 sm:rounded-l-card animate-[slidein_.2s_ease-in-out]">
        <header className="flex items-center justify-between border-b border-slate-100 px-5 py-4
                           dark:border-slate-700">
          <h2 className="text-lg font-semibold">{title}</h2>
          <button
            onClick={onClose}
            className="rounded-lg p-1 text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-700"
            aria-label="Close"
          >
            ✕
          </button>
        </header>
        <div className="flex-1 overflow-y-auto px-5 py-4">{children}</div>
      </div>
    </div>
  );
}
