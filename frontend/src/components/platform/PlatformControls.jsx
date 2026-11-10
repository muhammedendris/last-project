import { useEffect, useState } from "react";
import EmptyState from "../ui/EmptyState.jsx";
import Spinner from "../ui/Spinner.jsx";
import { errorMessage } from "../../lib/apiClient.js";

export function usePlatformFilters(initial = {}) {
  const [filters, setFilters] = useState({ search: "", ...initial, page: 1 });
  const [search, setSearch] = useState("");
  useEffect(() => {
    const timer = window.setTimeout(() => setFilters((current) => current.search === search ? current : ({ ...current, search, page: 1 })), 300);
    return () => window.clearTimeout(timer);
  }, [search]);
  const change = (key, value) => setFilters((current) => {
    const next = { ...current, [key]: value, page: key === "page" ? value : 1 };
    if (value === "") delete next[key];
    return next;
  });
  return { filters, change, search, setSearch };
}

export function PlatformPagination({ data, onPage }) {
  if (!data || data.num_pages <= 1) return null;
  return <nav aria-label="Results pages" className="flex flex-wrap items-center justify-between gap-3">
    <button className="btn-ghost" disabled={!data.previous} onClick={() => onPage(data.page - 1)}>Previous</button>
    <span className="text-sm text-slate-500">Page {data.page} of {data.num_pages} · {data.count} results</span>
    <button className="btn-ghost" disabled={!data.next} onClick={() => onPage(data.page + 1)}>Next</button>
  </nav>;
}

export function PlatformLoadState({ query, noun }) {
  if (query.isLoading) return <div className="flex items-center justify-center gap-3 py-16 text-slate-500" role="status"><Spinner />Loading {noun}…</div>;
  if (query.error) return <EmptyState title={`Could not load ${noun}`} message={errorMessage(query.error)} action={<button className="btn-ghost mt-2" onClick={() => query.refetch()}>Try again</button>} />;
  return null;
}

export function FilterSelect({ label, value, onChange, children }) {
  return <label className="block min-w-0 text-xs font-medium text-slate-500"><span>{label}</span>
    <select aria-label={label} className="input mt-1" value={value || ""} onChange={(event) => onChange(event.target.value)}>{children}</select>
  </label>;
}
