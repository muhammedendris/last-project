import { useEffect, useMemo, useState } from "react";
import { useConsultants } from "../../api/consultants.js";
import EmptyState from "../ui/EmptyState.jsx";
import Icon from "../ui/Icon.jsx";
import Spinner from "../ui/Spinner.jsx";

function initials(name = "") {
  return name.split(/\s+/).filter(Boolean).slice(0, 2).map((part) => part[0]).join("").toUpperCase();
}

function Rating({ value }) {
  const rating = Number(value || 0);
  return (
    <span className="inline-flex items-center gap-1 text-sm font-medium text-amber-600 dark:text-amber-400">
      <Icon name="star" className="h-4 w-4 shrink-0" />
      {rating > 0 ? rating.toFixed(1) : "New"}
    </span>
  );
}

const CONSULTANT_DOCUMENTS = [
  { urlKey: "cv_url", label: "CV" },
  { urlKey: "experience_url", label: "Experience" },
  { urlKey: "license_url", label: "License" },
];

export default function ConsultantDirectory({
  onSelect,
  selectedTenantId,
  actionLabel = "Assign to project",
  compact = false,
}) {
  const [search, setSearch] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [filters, setFilters] = useState({
    specialization: "",
    location: "",
    min_experience: "",
    min_rating: "",
    ordering: "-average_rating",
  });

  useEffect(() => {
    const timer = setTimeout(() => setDebouncedSearch(search.trim()), 300);
    return () => clearTimeout(timer);
  }, [search]);

  const params = useMemo(() => {
    const next = { page_size: 100, ordering: filters.ordering };
    if (debouncedSearch) next.search = debouncedSearch;
    if (filters.specialization) next.specialization = filters.specialization;
    if (filters.location) next.location = filters.location;
    if (filters.min_experience) next.min_experience = filters.min_experience;
    if (filters.min_rating) next.min_rating = filters.min_rating;
    return next;
  }, [debouncedSearch, filters]);

  const { data, isLoading, isFetching, isError } = useConsultants(params);
  const consultants = Array.isArray(data) ? data : data?.results || [];
  const setFilter = (key) => (event) => {
    setFilters((current) => ({ ...current, [key]: event.target.value }));
  };

  return (
    <div className="space-y-4">
      <div className="card space-y-3">
        <div className="relative">
          <Icon name="search" className="pointer-events-none absolute left-3 top-3 h-5 w-5 text-slate-400" />
          <input className="input pl-10" value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="Search name, specialization, license or expertise"
            aria-label="Search consultants" />
        </div>
        <div className={`grid gap-3 ${compact ? "sm:grid-cols-2" : "sm:grid-cols-2 xl:grid-cols-5"}`}>
          <input className="input" value={filters.specialization} onChange={setFilter("specialization")}
            placeholder="Specialization" aria-label="Filter by specialization" />
          <input className="input" value={filters.location} onChange={setFilter("location")}
            placeholder="Location" aria-label="Filter by location" />
          <select className="input" value={filters.min_experience} onChange={setFilter("min_experience")}
            aria-label="Minimum experience">
            <option value="">Any experience</option>
            <option value="3">3+ years</option>
            <option value="5">5+ years</option>
            <option value="10">10+ years</option>
            <option value="15">15+ years</option>
          </select>
          <select className="input" value={filters.min_rating} onChange={setFilter("min_rating")}
            aria-label="Minimum rating">
            <option value="">Any rating</option>
            <option value="3">3.0+</option>
            <option value="4">4.0+</option>
            <option value="4.5">4.5+</option>
          </select>
          <select className="input" value={filters.ordering} onChange={setFilter("ordering")}
            aria-label="Sort consultants">
            <option value="-average_rating">Highest rated</option>
            <option value="-years_of_experience">Most experienced</option>
            <option value="tenant__name">Name A–Z</option>
          </select>
        </div>
      </div>

      {(isLoading || isFetching) && consultants.length === 0 ? (
        <div className="flex h-40 items-center justify-center text-brand"><Spinner className="h-7 w-7" /></div>
      ) : isError ? (
        <div className="rounded-lg bg-rose-50 px-4 py-3 text-sm text-rose-700 dark:bg-rose-950/40 dark:text-rose-300">
          The consultant directory could not be loaded.
        </div>
      ) : consultants.length === 0 ? (
        <EmptyState title="No consultants found" message="Try widening the search or removing a filter." />
      ) : (
        <div className={`grid gap-4 ${compact ? "lg:grid-cols-2" : "md:grid-cols-2 xl:grid-cols-3"}`}>
          {consultants.map((consultant) => {
            const selected = String(selectedTenantId ?? "") === String(consultant.tenant_id);
            return (
              <article key={consultant.id}
                className={`card flex h-full flex-col border transition ${selected
                  ? "border-brand ring-2 ring-brand/15"
                  : "border-transparent hover:-translate-y-0.5 hover:border-brand/30 hover:shadow-lg"}`}>
                <div className="flex items-start gap-3">
                  <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-brand-50 font-semibold text-brand dark:bg-brand/15">
                    {initials(consultant.name) || "C"}
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="flex items-start justify-between gap-2">
                      <h3 className="font-semibold text-slate-900 dark:text-white">{consultant.name}</h3>
                      <Rating value={consultant.average_rating} />
                    </div>
                    <p className="mt-0.5 text-sm font-medium text-brand dark:text-gold">
                      {consultant.specialization || "General construction consultancy"}
                    </p>
                  </div>
                </div>

                <div className="mt-4 flex flex-wrap gap-2 text-xs">
                  <span className="rounded-full bg-slate-100 px-2.5 py-1 text-slate-600 dark:bg-slate-700 dark:text-slate-300">
                    {consultant.years_of_experience} years experience
                  </span>
                  {consultant.license_number && (
                    <span className="rounded-full bg-emerald-50 px-2.5 py-1 text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-300">
                      License {consultant.license_number}
                    </span>
                  )}
                </div>

                <p className="mt-3 line-clamp-3 text-sm leading-6 text-slate-600 dark:text-slate-300">
                  {consultant.bio || "This consultant has not added a public biography yet."}
                </p>

                {CONSULTANT_DOCUMENTS.some((doc) => consultant[doc.urlKey]) && (
                  <div className="mt-3 flex flex-wrap gap-2">
                    {CONSULTANT_DOCUMENTS.filter((doc) => consultant[doc.urlKey]).map((doc) => (
                      <a
                        key={doc.urlKey}
                        href={consultant[doc.urlKey]}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1.5 rounded-full border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-brand hover:border-brand/40 hover:underline dark:border-slate-600 dark:bg-slate-800 dark:text-gold"
                      >
                        <Icon name="document" className="h-3.5 w-3.5" />
                        {doc.label}
                      </a>
                    ))}
                  </div>
                )}

                <dl className="mt-4 space-y-1 text-xs text-slate-500 dark:text-slate-400">
                  {consultant.address && <div><dt className="sr-only">Location</dt><dd>{consultant.address}</dd></div>}
                  {consultant.contact_email && <div><dt className="sr-only">Email</dt><dd>{consultant.contact_email}</dd></div>}
                  {consultant.phone && <div><dt className="sr-only">Phone</dt><dd>{consultant.phone}</dd></div>}
                </dl>

                {onSelect && (
                  <button type="button" onClick={() => onSelect(consultant)}
                    className={selected ? "btn-primary mt-5 w-full" : "btn-ghost mt-5 w-full"}>
                    {selected ? "Selected" : actionLabel}
                  </button>
                )}
              </article>
            );
          })}
        </div>
      )}
    </div>
  );
}
