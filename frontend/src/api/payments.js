import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "../lib/apiClient.js";

export function useCertificates(params = {}) {
  return useQuery({
    queryKey: ["certificates", params],
    queryFn: async () => (await api.get("/payments/certificates/", { params })).data,
  });
}

export function useCertificate(id) {
  return useQuery({
    queryKey: ["certificate", id],
    queryFn: async () => (await api.get(`/payments/certificates/${id}/`)).data,
    enabled: !!id,
  });
}

export function useRaiseCertificate() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (payload) =>
      (await api.post("/payments/certificates/raise/", payload)).data,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["certificates"] }),
  });
}

// Generic workflow-action hook: verify / resubmit / record-payment.
export function useCertificateAction(action) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, ...payload }) =>
      (await api.post(`/payments/certificates/${id}/${action}/`, payload)).data,
    onSuccess: () => Promise.all(
      ["certificates", "certificate", "budget-plans", "expenses", "dashboard", "notifications"].map((key) => qc.invalidateQueries({ queryKey: [key] }))
    ),
  });
}
