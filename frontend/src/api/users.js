import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "../lib/apiClient.js";

// Member (sub-user) management. Mounted under /tenant/ because adding a member
// is tenant administration, not authentication; the backend serves the same
// viewset at /auth/users/ for backwards compatibility.
const BASE = "/tenant/users";

export function useUsers(params = {}) {
  return useQuery({
    queryKey: ["users", params],
    queryFn: async () => (await api.get(`${BASE}/`, { params })).data,
  });
}

/**
 * Roles the signed-in admin may assign, straight from the backend matrix.
 * Using this instead of a hard-coded list means the dropdown can never offer a
 * role the API would reject.
 */
export function useAssignableRoles() {
  return useQuery({
    queryKey: ["users", "assignable-roles"],
    queryFn: async () => (await api.get(`${BASE}/assignable-roles/`)).data,
    staleTime: 5 * 60 * 1000, // the matrix is static for a given tenant type
  });
}

export function useCreateUser() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (payload) => (await api.post(`${BASE}/`, payload)).data,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["users"] }),
  });
}

export function useUpdateUser() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, ...payload }) =>
      (await api.patch(`${BASE}/${id}/`, payload)).data,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["users"] }),
  });
}
