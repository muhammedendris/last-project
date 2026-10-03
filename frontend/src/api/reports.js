import { useQuery } from "@tanstack/react-query";
import { api } from "../lib/apiClient.js";

// Reporting endpoints (FREQ-9). Each returns a plain array.
export function useProjectProgressReport() {
  return useQuery({
    queryKey: ["report", "project-progress"],
    queryFn: async () => (await api.get("/reports/project-progress/")).data,
  });
}

export function useBudgetVarianceReport() {
  return useQuery({
    queryKey: ["report", "budget-variance"],
    queryFn: async () => (await api.get("/reports/budget-variance/")).data,
  });
}

export function useMaterialStockReport() {
  return useQuery({
    queryKey: ["report", "material-stock"],
    queryFn: async () => (await api.get("/reports/material-stock/")).data,
  });
}
