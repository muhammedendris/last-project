import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import Icon from "./Icon.jsx";

/**
 * Row-level action dropdown ("⋯" kebab menu) for data tables.
 *
 * `items` is an array of `{ label, onSelect, danger?, disabled?, icon? }`.
 * Closes on outside click and on Escape, and the trigger is keyboard-reachable
 * with an accessible name, since an icon-only button has none otherwise.
 */
export default function ActionMenu({ items = [], label = "Row actions" }) {
  const [open, setOpen] = useState(false);
  const ref = useRef(null);
  const menuRef = useRef(null);
  const [position, setPosition] = useState({ top: 0, left: 0, width: 208 });

  useLayoutEffect(() => {
    if (!open) return;
    const placeMenu = () => {
      const trigger = ref.current.getBoundingClientRect();
      const width = Math.min(208, window.innerWidth - 32);
      const height = Math.min(menuRef.current?.scrollHeight || 0, window.innerHeight - 32);
      const top = trigger.bottom + height + 4 <= window.innerHeight - 16
        ? trigger.bottom + 4 : Math.max(16, trigger.top - height - 4);
      setPosition({ top, width, left: Math.max(16, Math.min(trigger.right - width, window.innerWidth - width - 16)) });
    };
    placeMenu();
    window.addEventListener("resize", placeMenu);
    window.addEventListener("scroll", placeMenu, true);
    return () => {
      window.removeEventListener("resize", placeMenu);
      window.removeEventListener("scroll", placeMenu, true);
    };
  }, [open]);

  useEffect(() => {
    if (!open) return undefined;
    const onDocClick = (e) => {
      if (!ref.current?.contains(e.target) && !menuRef.current?.contains(e.target)) setOpen(false);
    };
    const onKey = (e) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", onDocClick);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDocClick);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  const enabled = items.filter((i) => !i.hidden);
  if (enabled.length === 0) return null;

  return (
    <div className="relative inline-block text-left" ref={ref}>
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-label={label}
        aria-haspopup="menu"
        aria-expanded={open}
        className="inline-flex h-11 w-11 items-center justify-center rounded-lg text-slate-400 hover:bg-slate-100 hover:text-slate-600
                   dark:hover:bg-slate-700 dark:hover:text-slate-200"
      >
        <svg viewBox="0 0 24 24" className="h-5 w-5" fill="currentColor" aria-hidden="true">
          <circle cx="12" cy="5" r="1.75" />
          <circle cx="12" cy="12" r="1.75" />
          <circle cx="12" cy="19" r="1.75" />
        </svg>
      </button>

      {open && createPortal(
        <div
          ref={menuRef}
          role="menu"
          style={{ ...position, maxHeight: "calc(100dvh - 2rem)" }}
          className="fixed z-50 overflow-y-auto overscroll-contain rounded-lg border
                     border-slate-100 bg-white py-1 shadow-lg dark:border-slate-700
                     dark:bg-slate-800"
        >
          {enabled.map((item) => (
            <button
              key={item.label}
              role="menuitem"
              type="button"
              disabled={item.disabled}
              onClick={() => {
                setOpen(false);
                item.onSelect?.();
              }}
              className={`flex min-h-11 w-full items-center gap-2 px-3 py-2 text-left text-sm
                          disabled:cursor-not-allowed disabled:opacity-40 ${
                            item.danger
                              ? "text-rose-600 hover:bg-rose-50 dark:text-rose-400 dark:hover:bg-rose-950/40"
                              : "text-slate-700 hover:bg-slate-50 dark:text-slate-200 dark:hover:bg-slate-700"
                          }`}
            >
              {item.icon && <Icon name={item.icon} className="h-4 w-4 opacity-70" />}
              {item.label}
            </button>
          ))}
        </div>, document.body
      )}
    </div>
  );
}
