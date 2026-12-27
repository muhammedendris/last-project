import { useQuery } from "@tanstack/react-query";
import { api } from "../lib/apiClient.js";
import { fetchCollection } from "../lib/pagination.js";

export function useDashboard() {
  return useQuery({
    queryKey: ["dashboard"],
    queryFn: async () => (await api.get("/reports/dashboard/")).data,
  });
}

export function useRecommendations({ type, project, severity, limit = 12, offset = 0, refresh = 0 } = {}) {
  return useQuery({
    queryKey: ["recommendations", type ?? null, project ?? null, severity ?? null, limit, offset, refresh],
    refetchOnWindowFocus: true,
    refetchInterval: type === "ai" ? false : 60_000,
    queryFn: async ({ signal }) => {
      // Optional provider calls have their own filter so they never delay
      // operational alerts on the dashboard or project page.
      const params = { include_ai: type === "ai", limit, offset };
      if (type) params.type = type;
      if (project) params.project = project;
      if (severity) params.severity = severity;
      if (refresh > 0) params.refresh = "true";
      return (await api.get("/recommendations/", { params, signal })).data;
    },
  });
}

export function useRecommendationProjects() {
  return useQuery({
    queryKey: ["projects", "recommendation-options"],
    queryFn: async () => (await fetchCollection("/projects/", { ordering: "name" })).results,
  });
}

/**
 * Reference budget for a project being drafted (SRS line 1027).
 *
 * Only fires once the draft carries enough context to compare against history,
 * so an empty form does not spam the endpoint on every keystroke.
 */
export function useBudgetReference({ budget, location, startDate, endDate, excludeProject } = {}) {
  const enabled = Boolean(budget) && Number(budget) > 0;
  return useQuery({
    enabled,
    // Keep the previous card visible while a new figure is in flight — the
    // alternative flickers the card out on every digit typed.
    placeholderData: (previous) => previous,
    queryKey: ["budget-reference", budget ?? null, location ?? null,
               startDate ?? null, endDate ?? null, excludeProject ?? null],
    queryFn: async () => {
      const params = { budget };
      if (location) params.location = location;
      if (startDate) params.start_date = startDate;
      if (endDate) params.end_date = endDate;
      if (excludeProject) params.exclude_project = excludeProject;
      return (await api.get("/recommendations/budget-reference/", { params })).data;
    },
  });
}

export function useTenantUsage() {
  return useQuery({
    queryKey: ["tenant-usage"],
    queryFn: async () => (await api.get("/tenants/usage/")).data,
  });
}
