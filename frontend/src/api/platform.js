import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "../lib/apiClient.js";
import { fetchCollection } from "../lib/pagination.js";

// Super Admin (global) platform administration. Every endpoint here is gated by
// IsSuperAdmin on the backend — a tenant user gets a 403, so these hooks are
// only mounted behind the /platform route guard.
const BASE = "/platform";

/** Global KPI snapshot: tenant counts, active projects, MRR, plan mix. */
export function usePlatformMetrics() {
  return useQuery({
    queryKey: ["platform", "metrics"],
    queryFn: async () => (await api.get(`${BASE}/metrics/`)).data,
    refetchInterval: 60_000,
  });
}

/** Tenant directory. `params` accepts search, tenant_type, status, page. */
export function usePlatformTenants(params = {}) {
  return useQuery({
    queryKey: ["platform", "tenants", params],
    queryFn: async () => (await api.get(`${BASE}/tenants/`, { params })).data,
    placeholderData: (previous) => previous, // keep the table steady while filtering
  });
}

export function usePlatformSubscriptions(params = {}) {
  return useQuery({
    queryKey: ["platform", "subscriptions", params],
    queryFn: async () => (await api.get(`${BASE}/subscriptions/`, { params })).data,
  });
}

export function usePlatformActivity(limit = 25) {
  return useQuery({
    queryKey: ["platform", "activity", limit],
    queryFn: async () => (await api.get(`${BASE}/activity/`, { params: { limit } })).data,
    refetchInterval: 60_000,
  });
}

export function usePlatformPlans() {
  return useQuery({
    queryKey: ["platform", "plans"],
    queryFn: async () => (await api.get(`${BASE}/plans/`)).data,
  });
}

// Any mutation can change the KPI cards and the activity feed, so they all
// invalidate the whole "platform" key rather than trying to be surgical.
function usePlatformMutation(mutationFn) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["platform"] });
      qc.invalidateQueries({ queryKey: ["plans"] });
      qc.invalidateQueries({ queryKey: ["tenant-usage"] });
    },
  });
}

/** Onboard a tenant together with its first administrator. */
export function useOnboardTenant() {
  return usePlatformMutation(async (payload) =>
    (await api.post(`${BASE}/tenants/`, payload)).data
  );
}

export function useUpdateTenant() {
  return usePlatformMutation(async ({ id, ...payload }) =>
    (await api.patch(`${BASE}/tenants/${id}/`, payload)).data
  );
}

/** Suspend a tenant. Reversible — the workspace and its data are untouched. */
export function useSuspendTenant() {
  return usePlatformMutation(async ({ id, reason = "" }) =>
    (await api.post(`${BASE}/tenants/${id}/suspend/`, { reason })).data
  );
}

export function useActivateTenant() {
  return usePlatformMutation(async (id) =>
    (await api.post(`${BASE}/tenants/${id}/activate/`)).data
  );
}

/** Grant a plan directly, with no payment taken (platform-only capability). */
export function useAssignPlan() {
  return usePlatformMutation(async ({ id, plan_code }) =>
    (await api.post(`${BASE}/tenants/${id}/assign-plan/`, { plan_code })).data
  );
}

export function useTenantUsageById(id) {
  return useQuery({
    enabled: !!id,
    queryKey: ["platform", "tenant-usage", id],
    queryFn: async () => (await api.get(`${BASE}/tenants/${id}/usage/`)).data,
  });
}

export function usePlatformUsers(params = {}) {
  return useQuery({ queryKey: ["platform", "users", params], queryFn: async () => (await api.get(`${BASE}/users/`, { params })).data });
}

export function useSavePlatformUser() {
  return usePlatformMutation(async ({ id, ...payload }) =>
    (await (id ? api.patch(`${BASE}/users/${id}/`, payload) : api.post(`${BASE}/users/`, payload))).data);
}

export function useUpdatePlatformPlan() {
  return usePlatformMutation(async ({ id, ...payload }) => (await api.patch(`${BASE}/plans/${id}/`, payload)).data);
}

export function usePlatformTenantOptions() {
  return useQuery({ queryKey: ["platform", "tenant-options"], queryFn: async () => (await fetchCollection(`${BASE}/tenants/`, { ordering: "name" })).results });
}

export function usePlatformAudit(params = {}) {
  return useQuery({ queryKey: ["platform", "audit", params], queryFn: async () => (await api.get(`${BASE}/audit/`, { params })).data });
}

export function usePlatformSystem() {
  return useQuery({ queryKey: ["platform", "system"], queryFn: async () => (await api.get(`${BASE}/system/`)).data, refetchInterval: 60_000 });
}
