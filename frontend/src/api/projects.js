import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "../lib/apiClient.js";
import { fetchCollection } from "../lib/pagination.js";

export function useProjects(params = {}) {
  return useQuery({
    queryKey: ["projects", params],
    queryFn: async () => (await api.get("/projects/", { params })).data,
  });
}

export function useProject(id) {
  return useQuery({
    queryKey: ["project", id],
    queryFn: async () => (await api.get(`/projects/${id}/`)).data,
    enabled: !!id,
  });
}

export function useCreateProject() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (payload) => (await api.post("/projects/", payload)).data,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["projects"] }),
  });
}

export function useUpdateProject(id) {
  const qc = useQueryClient();
  return useMutation({ mutationFn: async (payload) => (await api.patch(`/projects/${id}/`, payload)).data,
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["project", id] }); qc.invalidateQueries({ queryKey: ["projects"] }); } });
}

export function useUpdateTask(projectId) {
  const qc = useQueryClient();
  return useMutation({ mutationFn: async ({ id, ...payload }) => (await api.patch(`/projects/tasks/${id}/`, payload)).data,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["tasks", projectId] }) });
}

export function useProjectTransition(id) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (status) =>
      (await api.post(`/projects/${id}/transition/`, { status })).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["project", id] });
      qc.invalidateQueries({ queryKey: ["projects"] });
    },
  });
}

// Appoint (or clear) the Consultant tenant supervising this project.
// Pass a tenant id from useConsultants(), or null to unassign.
export function useAssignConsultant(id) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (consultantTenantId) =>
      (await api.post(`/projects/${id}/assign-consultant/`, {
        consultant_tenant: consultantTenantId ?? null,
      })).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["project", id] });
      qc.invalidateQueries({ queryKey: ["projects"] });
    },
  });
}

// --- Tasks -----------------------------------------------------------------
export function useTasks(projectId) {
  return useQuery({
    queryKey: ["tasks", projectId],
    queryFn: async () =>
      fetchCollection("/projects/tasks/", { project: projectId }),
    enabled: !!projectId,
  });
}

export function useCreateTask(projectId) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (payload) => (await api.post("/projects/tasks/", payload)).data,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["tasks", projectId] }),
  });
}

export function useTaskTransition(projectId) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, status }) =>
      (await api.post(`/projects/tasks/${id}/transition/`, { status })).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["tasks", projectId] });
      qc.invalidateQueries({ queryKey: ["project", projectId] });
    },
  });
}

// --- Milestones ------------------------------------------------------------
export function useMilestones(projectId) {
  return useQuery({
    queryKey: ["milestones", projectId],
    queryFn: async () =>
      fetchCollection("/projects/milestones/", { project: projectId }),
    enabled: !!projectId,
  });
}

export function useCreateMilestone(projectId) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (payload) => (await api.post("/projects/milestones/", payload)).data,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["milestones", projectId] }),
  });
}

export function useUpdateMilestone(projectId) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, ...payload }) =>
      (await api.patch(`/projects/milestones/${id}/`, payload)).data,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["milestones", projectId] }),
  });
}

// --- Progress updates ------------------------------------------------------
export function useProgressUpdates(projectId) {
  return useQuery({
    queryKey: ["progress", projectId],
    queryFn: async () =>
      fetchCollection("/projects/progress/", { project: projectId }),
    enabled: !!projectId,
  });
}

export function useRecordProgress(projectId) {
  const qc = useQueryClient();
  return useMutation({
    // Uses the ProjectViewSet `record-progress` action, which also updates the
    // project's overall progress_percent.
    mutationFn: async (payload) =>
      (await api.post(`/projects/${projectId}/record-progress/`, payload)).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["progress", projectId] });
      qc.invalidateQueries({ queryKey: ["project", projectId] });
    },
  });
}
