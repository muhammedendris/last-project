import { useState } from "react";
import {
  downloadReport,
  useProjectProgressReport,
  useBudgetVarianceReport,
  useMaterialStockReport,
  useProjectPerformanceReport,
  useWorkforceAttendanceReport,
} from "../api/reports.js";
import { useProjects } from "../api/projects.js";
import Badge from "../components/ui/Badge.jsx";
import Spinner from "../components/ui/Spinner.jsx";
import EmptyState from "../components/ui/EmptyState.jsx";
import { errorMessage } from "../lib/apiClient.js";
import { formatCurrency, formatDate, formatNumber } from "../utils/format.js";

const REPORTS = [
  { key: "project-progress", label: "Project progress" },
  { key: "budget-variance", label: "Budget & expense" },
  { key: "workforce-attendance", label: "Workforce attendance" },
  { key: "material-stock", label: "Material stock" },
  { key: "project-performance", label: "Overall performance" },
];

const EMPTY_FILTERS = { project_id: "", start_date: "", end_date: "" };

function Loading() {
  return <div className="flex h-40 items-center justify-center text-brand"><Spinner className="h-7 w-7" /></div>;
}

function Table({ head, children }) {
  return (
    <div className="card table-scroll p-0">
      <table className="min-w-full text-sm">
        <thead className="border-b border-slate-100 text-left text-slate-500 dark:border-slate-700">
          <tr>{head}</tr>
        </thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  );
}

function ReportState({ query, emptyTitle, emptyMessage, children }) {
  if (query.isLoading) return <Loading />;
  if (query.isError) {
    return (
      <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
        {errorMessage(query.error, "Could not generate this report.")}
      </div>
    );
  }
  const rows = query.data || [];
  if (rows.length === 0) return <EmptyState title={emptyTitle} message={emptyMessage} />;
  return children(rows);
}

function ProgressReport({ filters }) {
  const query = useProjectProgressReport(filters);
  return (
    <ReportState query={query} emptyTitle="No projects" emptyMessage="No projects match the selected filters.">
      {(rows) => (
        <Table head={<>
          <th className="px-4 py-3">Code</th><th className="px-4 py-3">Name</th>
          <th className="px-4 py-3">Status</th><th className="px-4 py-3">Timeline</th>
          <th className="px-4 py-3 text-right">Progress</th>
        </>}>
          {rows.map((row) => (
            <tr key={row.id} className="border-b border-slate-50 dark:border-slate-700/50">
              <td className="px-4 py-3 font-mono text-xs text-slate-500">{row.code}</td>
              <td className="px-4 py-3 font-medium">{row.name}</td>
              <td className="px-4 py-3"><Badge status={row.status} label={row.status.replace(/_/g, " ")} /></td>
              <td className="px-4 py-3 text-slate-500">{formatDate(row.start_date)} → {formatDate(row.end_date)}</td>
              <td className="px-4 py-3 text-right font-medium">{row.progress_percent}%</td>
            </tr>
          ))}
        </Table>
      )}
    </ReportState>
  );
}

function VarianceReport({ filters }) {
  const query = useBudgetVarianceReport(filters);
  return (
    <ReportState query={query} emptyTitle="No budget data" emptyMessage="No budget data matches the selected filters.">
      {(rows) => (
        <Table head={<>
          <th className="px-4 py-3">Project</th><th className="px-4 py-3 text-right">Planned</th>
          <th className="px-4 py-3 text-right">Actual</th><th className="px-4 py-3 text-right">Used</th>
          <th className="px-4 py-3 text-right">Variance</th>
        </>}>
          {rows.map((row) => {
            const variance = Number(row.variance);
            return (
              <tr key={row.project_id} className="border-b border-slate-50 dark:border-slate-700/50">
                <td className="px-4 py-3 font-medium">{row.project}</td>
                <td className="px-4 py-3 text-right">{formatCurrency(row.planned)}</td>
                <td className="px-4 py-3 text-right">{formatCurrency(row.actual)}</td>
                <td className="px-4 py-3 text-right">{formatNumber(row.used_percent, 1)}%</td>
                <td className={`px-4 py-3 text-right font-medium ${variance < 0 ? "text-status-blocked" : "text-status-healthy"}`}>
                  {formatCurrency(variance)}
                </td>
              </tr>
            );
          })}
        </Table>
      )}
    </ReportState>
  );
}

function WorkforceReport({ filters }) {
  const query = useWorkforceAttendanceReport(filters);
  return (
    <ReportState query={query} emptyTitle="No attendance data" emptyMessage="No attendance records match the selected filters.">
      {(rows) => (
        <Table head={<>
          <th className="px-4 py-3">Project</th><th className="px-4 py-3">Worker</th>
          <th className="px-4 py-3 text-right">Present</th><th className="px-4 py-3 text-right">Absent</th>
          <th className="px-4 py-3 text-right">Late</th><th className="px-4 py-3 text-right">Attendance</th>
        </>}>
          {rows.map((row) => (
            <tr key={`${row.project_id}-${row.worker_id}`} className="border-b border-slate-50 dark:border-slate-700/50">
              <td className="px-4 py-3 font-medium">{row.project}</td>
              <td className="px-4 py-3">{row.worker}</td>
              <td className="px-4 py-3 text-right text-status-healthy">{row.present_days}</td>
              <td className="px-4 py-3 text-right text-status-blocked">{row.absent_days}</td>
              <td className="px-4 py-3 text-right text-amber-600">{row.late_days}</td>
              <td className="px-4 py-3 text-right font-medium">{formatNumber(row.attendance_rate, 1)}%</td>
            </tr>
          ))}
        </Table>
      )}
    </ReportState>
  );
}

function StockReport({ filters }) {
  const query = useMaterialStockReport(filters);
  return (
    <ReportState query={query} emptyTitle="No materials" emptyMessage="No material records match the selected filters.">
      {(rows) => (
        <Table head={<>
          <th className="px-4 py-3">Material</th><th className="px-4 py-3">Unit</th>
          <th className="px-4 py-3 text-right">Balance</th><th className="px-4 py-3 text-right">Issued</th>
          <th className="px-4 py-3 text-right">Minimum</th><th className="px-4 py-3">Status</th>
        </>}>
          {rows.map((row) => (
            <tr key={row.id} className="border-b border-slate-50 dark:border-slate-700/50">
              <td className="px-4 py-3 font-medium">{row.name}</td>
              <td className="px-4 py-3 text-slate-500">{row.unit}</td>
              <td className="px-4 py-3 text-right">{row.balance}</td>
              <td className="px-4 py-3 text-right">{row.issued_quantity}</td>
              <td className="px-4 py-3 text-right text-slate-500">{row.min_threshold}</td>
              <td className="px-4 py-3">
                <Badge status={row.below_threshold ? "blocked" : "present"} label={row.below_threshold ? "Low stock" : "OK"} />
              </td>
            </tr>
          ))}
        </Table>
      )}
    </ReportState>
  );
}

function PerformanceReport({ filters }) {
  const query = useProjectPerformanceReport(filters);
  const badgeStatus = (status) => ({ on_track: "present", at_risk: "late", critical: "blocked" }[status]);
  return (
    <ReportState query={query} emptyTitle="No performance data" emptyMessage="No projects match the selected filters.">
      {(rows) => (
        <Table head={<>
          <th className="px-4 py-3">Project</th><th className="px-4 py-3 text-right">Progress</th>
          <th className="px-4 py-3 text-right">Budget used</th><th className="px-4 py-3 text-right">Attendance</th>
          <th className="px-4 py-3 text-right">Overdue milestones</th><th className="px-4 py-3">Health</th>
        </>}>
          {rows.map((row) => (
            <tr key={row.project_id} className="border-b border-slate-50 dark:border-slate-700/50">
              <td className="px-4 py-3">
                <div className="font-medium">{row.project}</div>
                <div className="font-mono text-xs text-slate-500">{row.code}</div>
              </td>
              <td className="px-4 py-3 text-right">{row.progress_percent}%</td>
              <td className="px-4 py-3 text-right">{formatNumber(row.budget_used_percent, 1)}%</td>
              <td className="px-4 py-3 text-right">{formatNumber(row.attendance_rate, 1)}%</td>
              <td className="px-4 py-3 text-right">{row.milestones_overdue}</td>
              <td className="px-4 py-3">
                <Badge status={badgeStatus(row.performance_status)} label={row.performance_status.replace(/_/g, " ")} />
              </td>
            </tr>
          ))}
        </Table>
      )}
    </ReportState>
  );
}

export default function Reports() {
  const [type, setType] = useState("project-progress");
  const [draftFilters, setDraftFilters] = useState(EMPTY_FILTERS);
  const [filters, setFilters] = useState({});
  const [filterError, setFilterError] = useState("");
  const [downloadState, setDownloadState] = useState("");
  const [downloadError, setDownloadError] = useState("");
  const { data: projectsData } = useProjects({ page_size: 100 });
  const projects = projectsData?.results || [];

  function updateFilter(field) {
    return (event) => setDraftFilters((current) => ({ ...current, [field]: event.target.value }));
  }

  function generateReport(event) {
    event.preventDefault();
    setFilterError("");
    if (draftFilters.start_date && draftFilters.end_date && draftFilters.start_date > draftFilters.end_date) {
      setFilterError("End date must be on or after the start date.");
      return;
    }
    setFilters(Object.fromEntries(Object.entries(draftFilters).filter(([, value]) => value)));
  }

  function clearFilters() {
    setDraftFilters(EMPTY_FILTERS);
    setFilters({});
    setFilterError("");
  }

  async function exportCurrent(format) {
    setDownloadError("");
    setDownloadState(format);
    try {
      await downloadReport(type, format, filters);
    } catch (error) {
      setDownloadError(errorMessage(error, "Could not download this report."));
    } finally {
      setDownloadState("");
    }
  }

  return (
    <div className="space-y-6">
      <div className="page-header">
        <div>
          <h1 className="text-2xl font-semibold">Reports</h1>
          <p className="text-sm text-slate-500 dark:text-slate-400">Generate, filter and export project analytics.</p>
        </div>
        <div className="page-actions">
          <button className="btn-ghost" onClick={() => exportCurrent("pdf")} disabled={!!downloadState}>
            {downloadState === "pdf" ? <Spinner /> : "Download PDF"}
          </button>
          <button className="btn-primary" onClick={() => exportCurrent("xlsx")} disabled={!!downloadState}>
            {downloadState === "xlsx" ? <Spinner /> : "Download Excel"}
          </button>
        </div>
      </div>

      <form onSubmit={generateReport} className="card grid gap-4 md:grid-cols-4 md:items-end">
        <div>
          <label className="label">Project</label>
          <select className="input" value={draftFilters.project_id} onChange={updateFilter("project_id")}>
            <option value="">All visible projects</option>
            {projects.map((project) => <option key={project.id} value={project.id}>{project.name}</option>)}
          </select>
        </div>
        <div>
          <label className="label">Start date</label>
          <input className="input" type="date" value={draftFilters.start_date} onChange={updateFilter("start_date")} />
        </div>
        <div>
          <label className="label">End date</label>
          <input className="input" type="date" value={draftFilters.end_date} onChange={updateFilter("end_date")} />
        </div>
        <div className="flex gap-2">
          <button type="submit" className="btn-primary flex-1">Generate</button>
          <button type="button" className="btn-ghost" onClick={clearFilters}>Clear</button>
        </div>
        {filterError && <p className="text-sm text-rose-600 md:col-span-4">{filterError}</p>}
      </form>

      {downloadError && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700">{downloadError}</div>
      )}

      <div className="flex flex-wrap gap-2">
        {REPORTS.map((report) => (
          <button key={report.key} onClick={() => setType(report.key)}
            className={`rounded-lg px-4 py-2 text-sm font-medium transition ${
              type === report.key
                ? "bg-brand text-white"
                : "border border-slate-200 text-slate-600 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-700"
            }`}>
            {report.label}
          </button>
        ))}
      </div>

      {type === "project-progress" && <ProgressReport filters={filters} />}
      {type === "budget-variance" && <VarianceReport filters={filters} />}
      {type === "workforce-attendance" && <WorkforceReport filters={filters} />}
      {type === "material-stock" && <StockReport filters={filters} />}
      {type === "project-performance" && <PerformanceReport filters={filters} />}
    </div>
  );
}
