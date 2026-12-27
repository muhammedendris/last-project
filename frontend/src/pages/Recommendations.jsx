import { useSearchParams } from "react-router-dom";
import { useState } from "react";
import { useRecommendations, useRecommendationProjects } from "../api/insights.js";
import RecommendationCard from "../components/ui/RecommendationCard.jsx";
import EmptyState from "../components/ui/EmptyState.jsx";
import Spinner from "../components/ui/Spinner.jsx";
import Icon from "../components/ui/Icon.jsx";
import { errorMessage } from "../lib/apiClient.js";

const TYPES = { budget: "Budget", material: "Materials", supplier: "Suppliers", workforce: "Workforce", billing: "Plan usage", ai: "AI insights" };
const PAGE_SIZE = 12;

export default function Recommendations() {
  const [params, setParams] = useSearchParams();
  const type = params.get("type") || "";
  const project = params.get("project") || "";
  const severity = params.get("severity") || "";
  const rawPage = Number(params.get("page") || 1);
  const page = Number.isSafeInteger(rawPage) && rawPage > 0 ? rawPage : 1;
  const [refresh, setRefresh] = useState(0);
  const { data, isLoading, isFetching, error, refetch } = useRecommendations({ type, project, severity, limit: PAGE_SIZE, offset: (page - 1) * PAGE_SIZE, refresh });
  const { data: projects = [], error: projectError, refetch: reloadProjects } = useRecommendationProjects();

  function filter(key, value) {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value); else next.delete(key);
    if (key !== "page") next.delete("page");
    if ((key === "type" && ["ai", "billing"].includes(value)) || (key === "project" && value && ["ai", "billing"].includes(type))) {
      next.delete(key === "type" ? "project" : "type");
    }
    setParams(next);
  }

  const cards = data?.results || [];
  const summary = data?.summary?.by_severity || {};
  const filtered = Boolean(type || project || severity);

  return (
    <div className="space-y-6">
      <div className="page-header">
        <div>
          <div className="eyebrow mb-2">Plan your next action</div>
          <h1>Recommendations</h1>
          <p className="mt-1 text-sm text-slate-500">Budget, stock and workforce insights from your organisation’s recorded data.</p>
        </div>
        <button className="btn-ghost" disabled={isFetching} onClick={() => {
          if (type === "ai") setRefresh((value) => value + 1);
          else refetch();
        }}>
          {isFetching ? <Spinner className="h-4 w-4" /> : <Icon name="sparkles" className="h-4 w-4" />}
          {isFetching ? "Refreshing…" : "Refresh insights"}
        </button>
      </div>

      <div className="card space-y-4">
        <div className="grid gap-4 sm:grid-cols-3">
          <div>
            <label className="block text-sm font-medium" htmlFor="recommendation-project">Project</label>
            <select id="recommendation-project" className="input mt-1 w-full" value={project} onChange={(event) => filter("project", event.target.value)}>
              <option value="">All projects</option>
              {projects.map((item) => <option value={item.id} key={item.id}>{item.name}</option>)}
            </select>
          </div>
          <div>
            <label className="block text-sm font-medium" htmlFor="recommendation-type">Recommendation type</label>
            <select id="recommendation-type" className="input mt-1 w-full" value={type} onChange={(event) => filter("type", event.target.value)}>
              <option value="">All operational insights</option>
              {Object.entries(TYPES).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </select>
          </div>
          <div>
            <label className="block text-sm font-medium" htmlFor="recommendation-severity">Priority</label>
            <select id="recommendation-severity" className="input mt-1 w-full" value={severity} onChange={(event) => filter("severity", event.target.value)}>
              <option value="">All priorities</option>
              <option value="critical">Needs attention now</option>
              <option value="warning">Review soon</option>
              <option value="info">Suggestions</option>
            </select>
          </div>
        </div>
        {projectError && <p className="text-sm text-rose-600" role="alert">Project choices could not be loaded. <button className="underline" onClick={() => reloadProjects()}>Retry</button></p>}
        {filtered && <button className="section-link" onClick={() => setParams({})}>Clear filters</button>}
      </div>

      {isLoading ? (
        <div role="status" className="flex items-center justify-center gap-3 py-16 text-sm text-slate-500"><Spinner className="h-6 w-6" />Loading recommendations…</div>
      ) : error ? (
        <EmptyState title="Recommendations are unavailable" message={errorMessage(error)} action={<button className="btn-primary mt-3" onClick={() => refetch()}>Try again</button>} />
      ) : (
        <>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            {[["critical", "Needs attention now"], ["warning", "Review soon"], ["info", "Suggestions"]].map(([level, label]) => (
              <div className="card" key={level}><p className="text-xs text-slate-500">{label}</p><p className="mt-1 text-2xl font-semibold tabular-nums">{summary[level] || 0}</p></div>
            ))}
          </div>
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500" aria-live="polite">
            <span>{data?.count || 0} insight{data?.count === 1 ? "" : "s"}{filtered ? " matching your filters" : ""} · Highest priority first</span>
            {data?.generated_at && <span>Updated {new Date(data.generated_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}</span>}
          </div>
          {type === "ai" && data?.ai_status?.reason === "fallback" && (
            <div className="rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-800 dark:bg-amber-950/40 dark:text-amber-200">
              {data.ai_status.message}
            </div>
          )}
          {cards.length ? <div className="grid gap-4 lg:grid-cols-2">{cards.map((rec) => <RecommendationCard key={rec.id} rec={rec} />)}</div> : (
            <EmptyState
              title={type === "ai"
                ? (data?.ai_status?.available ?? data?.ai_available ? "No AI insights available" : "AI insights are not enabled")
                : "No recommendations to review"}
              message={type === "ai"
                ? (data?.ai_status?.message || "Operational insights remain available. AI commentary is optional and appears when a configured provider returns insights.")
                : "No alerts match the current data and filters. Recommendations update as budgets, purchases and attendance are recorded."}
              action={type === "ai" ? (
                <div className="mt-3 flex flex-wrap items-center justify-center gap-2">
                  {(data?.ai_status?.available ?? data?.ai_available) && (
                    <button className="btn-primary" disabled={isFetching} onClick={() => setRefresh((value) => value + 1)}>
                      {isFetching ? <Spinner className="h-4 w-4" /> : "Generate AI insights"}
                    </button>
                  )}
                  {filtered && <button className="btn-ghost" onClick={() => setParams({})}>View all operational insights</button>}
                </div>
              ) : (filtered ? <button className="btn-ghost mt-3" onClick={() => setParams({})}>View all operational insights</button> : undefined)}
            />
          )}
          {(page > 1 || data?.has_more) && <nav aria-label="Recommendation pages" className="flex items-center justify-between gap-3">
            <button className="btn-ghost" disabled={page <= 1} onClick={() => filter("page", String(page - 1))}>Previous</button>
            <span className="text-sm text-slate-500">Page {page}</span>
            <button className="btn-ghost" disabled={!data?.has_more} onClick={() => filter("page", String(page + 1))}>Next</button>
          </nav>}
          <details className="card text-sm text-slate-500">
            <summary className="cursor-pointer font-medium text-slate-700 dark:text-slate-200">How these recommendations are generated</summary>
            <p className="mt-3">Rules check low stock, budget consumption, supplier purchase prices, recorded attendance and plan usage. Suggestions support your decisions; they do not place orders or change assignments.</p>
            <p className="mt-2">{data?.completed_projects || 0} completed projects are available in your history. {data?.phase === 2 ? "Similar project estimates are available, with historical averages used when there is no suitable match." : `Similar project estimates become available after ${data?.history_required || 50} completed projects. Until then, reference budgets use the average of recorded positive budgets.`}</p>
            <p className="mt-2">Attendance insights use a seven-day window. Missing attendance records are not treated as absences. Supplier comparisons need at least two suppliers with recorded stock-in unit costs; a supplier with two or more purchases is marked as proven.</p>
          </details>
        </>
      )}
    </div>
  );
}
