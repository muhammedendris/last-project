import { useState } from "react";
import { Link } from "react-router-dom";
import { Chart as ChartJS, ArcElement, BarElement, CategoryScale, LinearScale, Tooltip, Legend } from "chart.js";
import { Doughnut, Bar } from "react-chartjs-2";
import { useDashboard, useRecommendations } from "../api/insights.js";
import { useAuth } from "../context/AuthContext.jsx";
import { useTheme } from "../context/ThemeContext.jsx";
import KpiTile from "../components/ui/KpiTile.jsx";
import RecommendationCard from "../components/ui/RecommendationCard.jsx";
import EmptyState from "../components/ui/EmptyState.jsx";
import Spinner from "../components/ui/Spinner.jsx";
import Icon from "../components/ui/Icon.jsx";
import { formatCurrency, formatNumber } from "../utils/format.js";
import { ROLES } from "../utils/roles.js";

ChartJS.register(ArcElement, BarElement, CategoryScale, LinearScale, Tooltip, Legend);

const STATUS_COLORS = {
  in_progress: "#3156b8", planned: "#a5b7e6", on_hold: "#e7bc65",
  completed: "#259e85", closed: "#94a3b8", cancelled: "#e47788", created: "#75b9cf",
};
const statusLabel = (value) => value.replace(/_/g, " ").replace(/^./, (letter) => letter.toUpperCase());
const compactNumber = (value) => new Intl.NumberFormat("en", { notation: "compact", maximumFractionDigits: 1 }).format(value);
function monthLabel(value) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleDateString("en", { month: "short", year: "2-digit" });
}

export default function Dashboard() {
  const { data, isLoading, isError, refetch } = useDashboard();
  const { data: recs, isLoading: recommendationsLoading, isError: recommendationsError, refetch: reloadRecommendations } = useRecommendations();
  const { user } = useAuth();
  const { theme } = useTheme();
  const [showAllRecommendations, setShowAllRecommendations] = useState(false);

  if (isLoading) {
    return <div className="flex h-64 items-center justify-center text-brand" role="status" aria-label="Loading dashboard"><Spinner className="h-8 w-8" /></div>;
  }
  if (isError || !data) {
    return <EmptyState title="Dashboard is unavailable" message="We couldn't load your project overview. Please try again." action={<button className="btn-primary mt-2" onClick={() => refetch()}>Try again</button>} />;
  }

  const statusData = data.projects_by_status || [];
  const totalProjects = statusData.reduce((total, item) => total + Number(item.count), 0);
  const monthly = data.monthly_expenses || [];
  const monthlyTotal = monthly.reduce((total, item) => total + Number(item.total), 0);
  const dark = theme === "dark";
  const chartText = dark ? "#b2bfd4" : "#8190a7";
  const chartGrid = dark ? "rgba(148,163,184,0.12)" : "#eef1f6";
  const donut = {
    labels: statusData.map((item) => statusLabel(item.status)),
    datasets: [{ data: statusData.map((item) => item.count), backgroundColor: statusData.map((item) => STATUS_COLORS[item.status] || "#94a3b8"), borderWidth: 0, hoverOffset: 4, spacing: 4, borderRadius: 4 }],
  };
  const bar = {
    labels: monthly.map((item) => monthLabel(item.month)),
    datasets: [{ label: "Expenses (ETB)", data: monthly.map((item) => Number(item.total)), backgroundColor: "#5476cb", hoverBackgroundColor: "#3156b8", borderRadius: 5, maxBarThickness: 36 }],
  };
  const tooltip = {
    backgroundColor: "#172944", titleFont: { family: "Segoe UI", size: 12 },
    bodyFont: { family: "Segoe UI", size: 12 }, padding: 12, cornerRadius: 10, displayColors: false,
  };
  const budgetPercent = Number(data.budget_consumption_percent) || 0;
  const remainingBudget = Number(data.total_budget) - Number(data.total_spent);
  const recommendations = recs?.results || [];
  const visibleRecommendations = showAllRecommendations ? recommendations : recommendations.slice(0, 4);

  return (
    <div className="space-y-6">
      <div className="page-header">
        <div>
          <div className="eyebrow mb-2">Your portfolio, at a glance</div>
          <h1>Dashboard</h1>
          <p className="text-sm text-slate-500">Welcome back{user?.full_name ? `, ${user.full_name.split(" ")[0]}` : ""}. Here's how your projects are moving.</p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <span className="hidden items-center gap-2 text-xs text-slate-500 md:inline-flex"><Icon name="calendar" className="h-4 w-4" />{new Date().toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" })}</span>
          <Link to="/reports" className="btn-ghost"><Icon name="chart" className="h-4 w-4" /> View reports</Link>
        </div>
      </div>

      {user?.role === ROLES.CONSULTANT && (
        <div className="card flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="font-semibold">Your consultant profile</h2>
            <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
              Upload your CV, work experience and professional license so clients can review them in the consultant directory.
            </p>
          </div>
          <Link to="/consultant-profile" className="btn-primary">Manage profile</Link>
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiTile label="Active projects" value={data.active_projects} icon="building" hint="Across your project portfolio" />
        <KpiTile label="Budget consumption" value={data.budget_consumption_percent} suffix="%" icon="wallet" tone={budgetPercent > 90 ? "blocked" : "healthy"} hint="Of the total allocated budget" />
        <KpiTile label="Attendance rate" value={data.attendance_rate} suffix="%" icon="users" tone="healthy" hint="Workforce attendance recorded" />
        <KpiTile label="Low-stock alerts" value={data.low_stock_count} icon="cube" tone={data.low_stock_count > 0 ? "atrisk" : "healthy"} hint={data.low_stock_count > 0 ? "Materials that need your attention" : "Stock levels are within thresholds"} />
      </div>

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        <section className="card xl:col-span-2">
          <div className="mb-5 flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="font-semibold">Spending overview</h2>
              <p className="mt-1 text-xs text-slate-500">Monthly expenses across your projects</p>
            </div>
            <Link to="/expenses" className="section-link">View expenses <Icon name="arrowRight" className="h-3.5 w-3.5" /></Link>
          </div>
          <div className="mb-5 flex flex-wrap items-baseline gap-2">
            <span className="text-2xl font-semibold tracking-tight">{formatCurrency(monthlyTotal)}</span>
            <span className="text-xs text-slate-400">in the displayed period</span>
          </div>
          {monthly.length ? (
            <div className="chart-frame">
              <Bar data={bar} options={{
                responsive: true, maintainAspectRatio: false,
                plugins: { legend: { display: false }, tooltip: { ...tooltip, callbacks: { label: (context) => formatCurrency(context.raw) } } },
                scales: {
                  x: { grid: { display: false }, border: { display: false }, ticks: { color: chartText, font: { size: 11 }, maxRotation: 0 } },
                  y: { beginAtZero: true, border: { display: false }, grid: { color: chartGrid }, ticks: { color: chartText, font: { size: 10 }, maxTicksLimit: 5, padding: 10, callback: compactNumber } },
                },
              }} aria-label="Monthly expenses bar chart" />
            </div>
          ) : <EmptyState title="Your spending overview starts here" message="Recorded expenses will appear in this chart." />}
        </section>

        <section className="card">
          <div className="flex items-start justify-between gap-2">
            <div><h2 className="font-semibold">Project status</h2><p className="mt-1 text-xs text-slate-500">The shape of your portfolio</p></div>
            <Link to="/projects" className="section-link" aria-label="View all projects"><Icon name="arrowRight" className="h-4 w-4" /></Link>
          </div>
          {totalProjects ? (
            <>
              <div className="relative mx-auto my-5 h-52 w-full max-w-60">
                <Doughnut data={donut} options={{ responsive: true, maintainAspectRatio: false, cutout: "80%", plugins: { legend: { display: false }, tooltip } }} aria-label="Projects grouped by status" />
                <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
                  <span className="text-4xl font-semibold tracking-tight">{formatNumber(totalProjects)}</span>
                  <span className="mt-1 text-xs text-slate-500">Total projects</span>
                </div>
              </div>
              <div className="grid grid-cols-2 gap-x-4 gap-y-3 border-t border-slate-100 pt-4 dark:border-slate-700">
                {statusData.map((item) => <div key={item.status} className="flex items-center gap-2 text-[11px]">
                  <span className="h-2 w-2 shrink-0 rounded-full" style={{ backgroundColor: STATUS_COLORS[item.status] || "#94a3b8" }} />
                  <span className="text-slate-500">{statusLabel(item.status)}</span><span className="ml-auto font-semibold">{item.count}</span>
                </div>)}
              </div>
            </>
          ) : <div className="mt-6"><EmptyState title="No projects yet" message="Your project status breakdown will appear here." /></div>}
        </section>
      </div>

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        <section className="card dashboard-budget">
          <div className="flex items-center gap-2 text-sm font-medium text-white"><Icon name="wallet" className="h-4 w-4 text-gold" /> Budget at a glance</div>
          <p className="mt-6 text-xs text-[#b7c6dc]">{remainingBudget < 0 ? "Over budget" : "Remaining budget"}</p>
          <p className="mt-2 break-words text-3xl font-semibold tracking-tight text-white">{formatCurrency(Math.abs(remainingBudget))}</p>
          <div className="mt-6 h-2 overflow-hidden rounded-full bg-white/10" role="progressbar" aria-label="Budget consumed" aria-valuenow={Math.min(100, Math.max(0, budgetPercent))} aria-valuemin={0} aria-valuemax={100} aria-valuetext={`${budgetPercent}% of budget consumed`}>
            <div className={`h-full rounded-full ${budgetPercent > 90 ? "bg-rose-400" : "bg-gold"}`} style={{ width: `${Math.min(100, Math.max(0, budgetPercent))}%` }} />
          </div>
          <p className="mt-2 text-[11px] text-[#b7c6dc]">{formatNumber(budgetPercent, 1)}% of budget used</p>
          <dl className="mt-5 space-y-3 border-t border-white/10 pt-5 text-xs">
            <div className="flex flex-wrap justify-between gap-2"><dt className="text-[#b7c6dc]">Total budget</dt><dd className="font-semibold text-white">{formatCurrency(data.total_budget)}</dd></div>
            <div className="flex flex-wrap justify-between gap-2"><dt className="text-[#b7c6dc]">Total spent</dt><dd className="font-semibold text-white">{formatCurrency(data.total_spent)}</dd></div>
          </dl>
          <Link to="/reports" className="mt-5 inline-flex min-h-9 items-center gap-2 text-xs font-semibold text-gold hover:text-white">Explore financial reports <Icon name="arrowRight" className="h-3.5 w-3.5" /></Link>
        </section>

        <section className="card xl:col-span-2">
          <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2"><span className="rounded-lg bg-brand-50 p-2 text-brand dark:bg-slate-700 dark:text-blue-300"><Icon name="sparkles" className="h-4 w-4" /></span><h2 className="font-semibold">Recommendations</h2></div>
            {!recommendationsLoading && !recommendationsError && <span className="text-xs text-slate-500">{recommendations.length} insight{recommendations.length === 1 ? "" : "s"}</span>}
          </div>
          {recommendationsLoading ? (
            <div className="flex min-h-48 items-center justify-center gap-2 text-sm text-slate-500" role="status"><Spinner /> Loading your insights...</div>
          ) : recommendationsError ? (
            <EmptyState title="Insights are unavailable" message="Try again to load recommendations for your projects." action={<button className="btn-ghost mt-2" onClick={() => reloadRecommendations()}>Try again</button>} />
          ) : recommendations.length ? (
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
              {visibleRecommendations.map((rec, index) => <RecommendationCard key={rec.id || `${rec.type}-${rec.title}-${index}`} rec={rec} />)}
            </div>
          ) : <EmptyState title="You're all caught up" message="Insights and suggestions for your projects will appear here." />}
          {recommendations.length > 4 && <button className="section-link mt-3" onClick={() => setShowAllRecommendations((value) => !value)}>{showAllRecommendations ? "Show fewer insights" : `View all ${recommendations.length} insights`} <Icon name="arrowRight" className="h-3.5 w-3.5" /></button>}
          <Link to="/recommendations" className="section-link mt-3 flex items-center gap-1">Open recommendations <Icon name="arrowRight" className="h-3.5 w-3.5 shrink-0" /></Link>
        </section>
      </div>
    </div>
  );
}
