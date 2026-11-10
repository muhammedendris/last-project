import { useQuery } from "@tanstack/react-query";
import { api } from "../lib/apiClient.js";

// Reporting endpoints (FREQ-9/UC-06). Each returns a plain array.
export function useProjectProgressReport(params = {}) {
  return useQuery({
    queryKey: ["report", "project-progress", params],
    queryFn: async () => (await api.get("/reports/project-progress/", { params })).data,
  });
}

export function useBudgetVarianceReport(params = {}) {
  return useQuery({
    queryKey: ["report", "budget-variance", params],
    queryFn: async () => (await api.get("/reports/budget-variance/", { params })).data,
  });
}

export function useMaterialStockReport(params = {}) {
  return useQuery({
    queryKey: ["report", "material-stock", params],
    queryFn: async () => (await api.get("/reports/material-stock/", { params })).data,
  });
}

export function useWorkforceAttendanceReport(params = {}) {
  return useQuery({
    queryKey: ["report", "workforce-attendance", params],
    queryFn: async () => (await api.get("/reports/workforce-attendance/", { params })).data,
  });
}

export function useProjectPerformanceReport(params = {}) {
  return useQuery({
    queryKey: ["report", "project-performance", params],
    queryFn: async () => (await api.get("/reports/project-performance/", { params })).data,
  });
}

export async function downloadReport(reportType, format, params = {}) {
  const response = await api.get("/reports/export/", {
    params: { ...params, report_type: reportType, export_format: format },
    responseType: "blob",
  });
  const url = URL.createObjectURL(response.data);
  const link = document.createElement("a");
  link.href = url;
  link.download = `${reportType}.${format}`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}
