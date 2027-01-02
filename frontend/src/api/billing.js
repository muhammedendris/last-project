import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "../lib/apiClient.js";

// Plan catalogue is a public, unpaginated endpoint (AllowAny on the backend).
export function usePlans() {
  return useQuery({
    queryKey: ["plans"],
    queryFn: async () => (await api.get("/tenants/plans/")).data,
  });
}

export function useUsage() {
  return useQuery({
    queryKey: ["tenant-usage"],
    queryFn: async () => (await api.get("/tenants/usage/")).data,
  });
}

export function useSubscription() {
  return useQuery({
    queryKey: ["subscription"],
    queryFn: async () => (await api.get("/tenants/subscription/")).data,
  });
}

// The signed-in user's organisation (GET /tenants/me/).
export function useMyTenant() {
  return useQuery({
    queryKey: ["tenant", "me"],
    queryFn: async () => (await api.get("/tenants/me/")).data,
  });
}

// Update the organisation's name / contact details (tenant admin only).
export function useUpdateTenant() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (payload) => (await api.patch("/tenants/me/", payload)).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["tenant", "me"] });
      qc.invalidateQueries({ queryKey: ["consultants"] });
    },
  });
}

export function useSubscribe() {
  const qc = useQueryClient();
  return useMutation({
    // { plan_code, provider } — the Free plan applies at once and returns a
    // subscription; a paid plan returns { checkout_url, tx_ref } to redirect to.
    mutationFn: async (payload) => (await api.post("/tenants/subscribe/", payload)).data,
    onSuccess: (result) => {
      // Hosted checkout has not changed the plan yet. Avoid starting requests
      // while the browser may be navigating away to complete payment.
      if (result?.checkout_url) return;
      qc.invalidateQueries({ queryKey: ["subscription"] });
      qc.invalidateQueries({ queryKey: ["tenant-usage"] });
    },
  });
}

// Polls Chapa while its hosted success/receipt page remains open in another tab.
export function useVerifyChapa() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (txRef) =>
      (await api.post("/tenants/chapa/verify/", { tx_ref: txRef })).data,
    onSuccess: (transaction) => {
      if (transaction.status !== "success") return;
      qc.invalidateQueries({ queryKey: ["subscription"] });
      qc.invalidateQueries({ queryKey: ["tenant-usage"] });
    },
  });
}
