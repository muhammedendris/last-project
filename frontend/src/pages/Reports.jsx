import { useState } from "react";
import {
  useProjectProgressReport,
  useBudgetVarianceReport,
  useMaterialStockReport,
} from "../api/reports.js";
import Badge from "../components/ui/Badge.jsx";
import Spinner from "../components/ui/Spinner.jsx";
import EmptyState from "../components/ui/EmptyState.jsx";
import { formatCurrency, formatDate } from "../utils/format.js";

const REPORTS = [
  { key: "progress", label: "Project progress" },
  { key: "variance", label: "Budget variance" },
  { key: "stock", label: "Material stock" },
];

function Loading() {
  return <div className="flex h-40 items-center justify-center text-brand"><Spinner className="h-7 w-7" /></div>;
}

function Table({ head, children }) {
  return (
    <div className="card overflow-x-auto p-0">
      <table className="min-w-full text-sm">
        <thead className="border-b border-slate-100 text-left text-slate-500 dark:border-slate-700">
          <tr>{head}</tr>
        </thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  );
}

function ProgressReport() {
  const { data, isLoading } = useProjectProgressReport();
  if (isLoading) return <Loading />;
  const rows = data || [];
  if (rows.length === 0) return <EmptyState title="No projects" message="Project progress will appear here." />;
  return (
    <Table head={<>
      <th className="px-4 py-2">Code</th><th className="px-4 py-2">Name</th>
      <th className="px-4 py-2">Status</th><th className="px-4 py-2">Timeline</th>
      <th className="px-4 py-2 text-right">Progress</th>
    </>}>
      {rows.map((r) => (
        <tr key={r.id} className="border-b border-slate-50 dark:border-slate-700/50">
          <td className="px-4 py-2 font-mono text-xs text-slate-500">{r.code}</td>
          <td className="px-4 py-2 font-medium">{r.name}</td>
          <td className="px-4 py-2"><Badge status={r.status} label={r.status.replace(/_/g, " ")} /></td>
          <td className="px-4 py-2 text-slate-500">{formatDate(r.start_date)} → {formatDate(r.end_date)}</td>
          <td className="px-4 py-2 text-right font-medium">{r.progress_percent}%</td>
        </tr>
      ))}
    </Table>
  );
}

function VarianceReport() {
  const { data, isLoading } = useBudgetVarianceReport();
  if (isLoading) return <Loading />;
  const rows = data || [];
  if (rows.length === 0) return <EmptyState title="No budget data" message="Budget variance will appear here." />;
  return (
    <Table head={<>
      <th className="px-4 py-2">Project</th>
      <th className="px-4 py-2 text-right">Planned</th>
      <th className="px-4 py-2 text-right">Actual</th>
      <th className="px-4 py-2 text-right">Variance</th>
    </>}>
      {rows.map((r) => {
        const variance = Number(r.variance);
        return (
          <tr key={r.project_id} className="border-b border-slate-50 dark:border-slate-700/50">
            <td className="px-4 py-2 font-medium">{r.project}</td>
            <td className="px-4 py-2 text-right">{formatCurrency(r.planned)}</td>
            <td className="px-4 py-2 text-right">{formatCurrency(r.actual)}</td>
            <td className={`px-4 py-2 text-right font-medium ${variance < 0 ? "text-status-blocked" : "text-status-healthy"}`}>
              {formatCurrency(variance)}
            </td>
          </tr>
        );
      })}
    </Table>
  );
}

function StockReport() {
  const { data, isLoading } = useMaterialStockReport();
  if (isLoading) return <Loading />;
  const rows = data || [];
  if (rows.length === 0) return <EmptyState title="No materials" message="Material stock levels will appear here." />;
  return (
    <Table head={<>
      <th className="px-4 py-2">Material</th><th className="px-4 py-2">Unit</th>
      <th className="px-4 py-2 text-right">Balance</th><th className="px-4 py-2 text-right">Min</th>
      <th className="px-4 py-2">Status</th>
    </>}>
      {rows.map((r) => (
        <tr key={r.id} className="border-b border-slate-50 dark:border-slate-700/50">
          <td className="px-4 py-2 font-medium">{r.name}</td>
          <td className="px-4 py-2 text-slate-500">{r.unit}</td>
          <td className="px-4 py-2 text-right">{r.balance}</td>
          <td className="px-4 py-2 text-right text-slate-500">{r.min_threshold}</td>
          <td className="px-4 py-2">
            <Badge status={r.below_threshold ? "blocked" : "present"} label={r.below_threshold ? "Low stock" : "OK"} />
          </td>
        </tr>
      ))}
    </Table>
  );
}

export default function Reports() {
  const [type, setType] = useState("progress");
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Reports</h1>
        <p className="text-sm text-slate-500 dark:text-slate-400">Project, budget and inventory analytics.</p>
      </div>

      <div className="flex flex-wrap gap-2">
        {REPORTS.map((r) => (
          <button key={r.key} onClick={() => setType(r.key)}
            className={`rounded-lg px-4 py-2 text-sm font-medium transition ${
              type === r.key
                ? "bg-brand text-white"
                : "border border-slate-200 text-slate-600 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-700"
            }`}>
            {r.label}
          </button>
        ))}
      </div>

      {type === "progress" && <ProgressReport />}
      {type === "variance" && <VarianceReport />}
      {type === "stock" && <StockReport />}
    </div>
  );
}
