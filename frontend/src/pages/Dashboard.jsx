import {
  Chart as ChartJS,
  ArcElement,
  BarElement,
  CategoryScale,
  LinearScale,
  Tooltip,
  Legend,
} from "chart.js";
import { Doughnut, Bar } from "react-chartjs-2";
import { useDashboard, useRecommendations } from "../api/insights.js";
import KpiTile from "../components/ui/KpiTile.jsx";
import RecommendationCard from "../components/ui/RecommendationCard.jsx";
import Spinner from "../components/ui/Spinner.jsx";
import { formatCurrency } from "../utils/format.js";

ChartJS.register(ArcElement, BarElement, CategoryScale, LinearScale, Tooltip, Legend);

const STATUS_COLORS = {
  in_progress: "#10b981",
  planned: "#1B2A6B",
  on_hold: "#f59e0b",
  completed: "#6366f1",
  closed: "#94a3b8",
  cancelled: "#f43f5e",
  created: "#0ea5e9",
};

export default function Dashboard() {
  const { data, isLoading } = useDashboard();
  const { data: recs } = useRecommendations();

  if (isLoading || !data) {
    return (
      <div className="flex h-64 items-center justify-center text-brand">
        <Spinner className="h-8 w-8" />
      </div>
    );
  }

  const statusData = data.projects_by_status || [];
  const donut = {
    labels: statusData.map((s) => s.status),
    datasets: [
      {
        data: statusData.map((s) => s.count),
        backgroundColor: statusData.map((s) => STATUS_COLORS[s.status] || "#94a3b8"),
        borderWidth: 0,
      },
    ],
  };

  const monthly = data.monthly_expenses || [];
  const bar = {
    labels: monthly.map((m) => m.month),
    datasets: [
      {
        label: "Expenses (ETB)",
        data: monthly.map((m) => Number(m.total)),
        backgroundColor: "#1B2A6B",
        borderRadius: 6,
      },
    ],
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Dashboard</h1>
        <p className="text-sm text-slate-500">Portfolio overview across your projects.</p>
      </div>

      {/* KPI tiles */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <KpiTile label="Active projects" value={data.active_projects} tone="brand" />
        <KpiTile label="Budget consumption" value={data.budget_consumption_percent}
          suffix="%" tone={data.budget_consumption_percent > 90 ? "blocked" : "healthy"} />
        <KpiTile label="Attendance rate" value={data.attendance_rate} suffix="%" tone="healthy" />
        <KpiTile label="Low-stock alerts" value={data.low_stock_count}
          tone={data.low_stock_count > 0 ? "atrisk" : "healthy"} />
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        {/* Charts */}
        <div className="card lg:col-span-1">
          <h3 className="mb-4 font-semibold">Projects by status</h3>
          {statusData.length ? (
            <Doughnut data={donut} options={{ plugins: { legend: { position: "bottom" } } }} />
          ) : (
            <p className="py-8 text-center text-sm text-slate-400">No projects yet.</p>
          )}
        </div>

        <div className="card lg:col-span-2">
          <h3 className="mb-4 font-semibold">Monthly expenses</h3>
          {monthly.length ? (
            <Bar data={bar} options={{ plugins: { legend: { display: false } },
              scales: { y: { beginAtZero: true } } }} />
          ) : (
            <p className="py-8 text-center text-sm text-slate-400">No expenses recorded yet.</p>
          )}
        </div>
      </div>

      {/* Budget summary + recommendations */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="card lg:col-span-2">
          <h3 className="mb-3 font-semibold">Budget at a glance</h3>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <div className="text-sm text-slate-500">Total budget</div>
              <div className="text-xl font-semibold text-brand">{formatCurrency(data.total_budget)}</div>
            </div>
            <div>
              <div className="text-sm text-slate-500">Total spent</div>
              <div className="text-xl font-semibold text-status-atrisk">
                {formatCurrency(data.total_spent)}
              </div>
            </div>
          </div>
        </div>

        <div className="card lg:col-span-1">
          <div className="mb-3 flex items-center justify-between">
            <h3 className="font-semibold">Recommendations</h3>
            {recs?.phase === 2 && (
              <span
                className="rounded bg-brand/10 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-brand"
                title="Enough completed projects have accumulated for similarity-based estimates (SRS §6.3)"
              >
                Phase 2
              </span>
            )}
          </div>
          <div className="space-y-3">
            {recs?.results?.length ? (
              recs.results.map((r, i) => (
                <RecommendationCard key={`${r.type}-${r.title}-${i}`} rec={r} />
              ))
            ) : (
              <p className="text-sm text-slate-400">No recommendations right now.</p>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
