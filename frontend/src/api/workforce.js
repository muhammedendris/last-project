import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "../lib/apiClient.js";
import { fetchCollection } from "../lib/pagination.js";

export function useWorkers(params = {}) {
  return useQuery({
    queryKey: ["workers", params],
    queryFn: async () => (await api.get("/workforce/workers/", { params })).data,
  });
}

export function useCreateWorker() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (payload) => (await api.post("/workforce/workers/", payload)).data,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["workers"] }),
  });
}

export function useAssignments(params = {}) {
  return useQuery({
    queryKey: ["assignments", params],
    queryFn: () => fetchCollection("/workforce/assignments/", params),
  });
}

export function useCreateAssignment() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (payload) => (await api.post("/workforce/assignments/", payload)).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["assignments"] });
      qc.invalidateQueries({ queryKey: ["workers"] });
    },
  });
}

export function useAttendance(params = {}) {
  return useQuery({
    queryKey: ["attendance", params],
    queryFn: async () => (await api.get("/workforce/attendance/", { params })).data,
    enabled: Object.keys(params).length > 0,
  });
}

export function useBulkAttendance() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (payload) =>
      (await api.post("/workforce/attendance/bulk-submit/", payload)).data,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["attendance"] }),
  });
}
