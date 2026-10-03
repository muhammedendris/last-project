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

export function useSubscribe() {
  const qc = useQueryClient();
  return useMutation({
    // { plan_code, provider } — the Free plan applies at once and returns a
    // subscription; a paid plan returns { checkout_url, tx_ref } to redirect to.
    mutationFn: async (payload) => (await api.post("/tenants/subscribe/", payload)).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["subscription"] });
      qc.invalidateQueries({ queryKey: ["tenant-usage"] });
    },
  });
}

// Settles a Chapa payment once the shopper is redirected back to /billing.
// Chapa also calls the backend's callback_url, but that cannot reach localhost,
// so in development this is what actually activates the plan.
export function useVerifyChapa() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (txRef) =>
      (await api.post("/tenants/chapa/verify/", { tx_ref: txRef })).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["subscription"] });
      qc.invalidateQueries({ queryKey: ["tenant-usage"] });
    },
  });
}
