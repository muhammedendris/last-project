import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "../../context/AuthContext.jsx";
import { getNavigation } from "./navigation.js";
import Icon from "../ui/Icon.jsx";

export default function WorkspaceSearch() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const dialog = useRef(null);
  const input = useRef(null);
  const [query, setQuery] = useState("");
  const results = getNavigation(user).filter((item) =>
    `${item.label} ${item.group}`.toLowerCase().includes(query.toLowerCase().trim())
  );

  function openSearch() {
    setQuery("");
    dialog.current?.showModal();
    input.current?.focus();
  }

  useEffect(() => {
    const shortcut = (event) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        if (dialog.current?.open) dialog.current.close();
        else openSearch();
      }
    };
    document.addEventListener("keydown", shortcut);
    return () => document.removeEventListener("keydown", shortcut);
  }, []);

  return (
    <>
      <button type="button" aria-label="Search workspace" onClick={openSearch}
        className="flex h-11 w-11 items-center justify-center gap-2 rounded-xl text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-700 xl:w-52 xl:justify-start xl:border xl:border-slate-200 xl:bg-slate-50/60 xl:px-3 dark:xl:border-slate-600 dark:xl:bg-slate-900/40">
        <Icon name="search" className="h-[18px] w-[18px] shrink-0" />
        <span className="hidden text-xs xl:inline">Find a page...</span>
        <kbd className="ml-auto hidden rounded border border-slate-200 px-1 text-[10px] dark:border-slate-600 xl:inline">Ctrl K</kbd>
      </button>
      <dialog ref={dialog} aria-labelledby="workspace-search-title"
        className="m-auto w-[calc(100%-2rem)] max-w-lg rounded-2xl border border-slate-200 bg-white p-0 text-slate-800 shadow-2xl backdrop:bg-slate-950/50 backdrop:backdrop-blur-sm dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
        onClick={(event) => { if (event.target === event.currentTarget) dialog.current.close(); }}>
        <div className="flex items-center justify-between px-5 pt-4">
          <h2 id="workspace-search-title" className="text-sm font-semibold">Find a page</h2>
          <button type="button" aria-label="Close search" className="flex h-10 w-10 items-center justify-center rounded-lg hover:bg-slate-100 dark:hover:bg-slate-700" onClick={() => dialog.current.close()}><Icon name="close" className="h-4 w-4" /></button>
        </div>
        <form className="px-5 pb-4" onSubmit={(event) => {
          event.preventDefault();
          if (results[0]) { dialog.current.close(); navigate(results[0].to); }
        }}>
          <input ref={input} className="input" aria-label="Search pages" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Projects, expenses, your team..." />
        </form>
        <nav aria-label="Search results" className="max-h-[55dvh] overflow-y-auto border-t border-slate-100 p-2 dark:border-slate-700">
          {results.map((item) => (
            <Link key={item.to} to={item.to} onClick={() => dialog.current.close()} className="flex min-h-12 items-center gap-3 rounded-xl px-3 py-3 text-sm hover:bg-brand-50 dark:hover:bg-slate-700">
              <Icon name={item.icon} className="h-5 w-5 text-slate-400" />
              <span className="font-medium">{item.label}</span>
              <span className="ml-auto text-[10px] text-slate-400">{item.group}</span>
            </Link>
          ))}
          {!results.length && <p className="px-3 py-8 text-center text-sm text-slate-500">No pages found. Try another name.</p>}
        </nav>
      </dialog>
    </>
  );
}
