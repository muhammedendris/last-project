import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "../lib/apiClient.js";

export function useBids(params = {}) {
  return useQuery({
    queryKey: ["bids", params],
    queryFn: async () => (await api.get("/bidding/", { params })).data,
  });
}

export function useCreateBid() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (payload) => (await api.post("/bidding/", payload)).data,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["bids"] }),
  });
}

export function useProposals(params = {}) {
  return useQuery({
    queryKey: ["proposals", params],
    queryFn: async () => (await api.get("/bidding/proposals/", { params })).data,
  });
}

export function useSubmitProposal(bidId) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (payload) =>
      (await api.post(`/bidding/${bidId}/submit-proposal/`, payload)).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["proposals"] });
      qc.invalidateQueries({ queryKey: ["bids"] });
    },
  });
}

export function useAwardBid(bidId) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (payload) => (await api.post(`/bidding/${bidId}/award/`, payload)).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["bids"] });
      qc.invalidateQueries({ queryKey: ["proposals"] });
      qc.invalidateQueries({ queryKey: ["projects"] });
    },
  });
}

export function useScoreProposal() {
  const qc = useQueryClient();
  return useMutation({ mutationFn: async ({ id, score }) => (await api.post(`/bidding/proposals/${id}/score/`, { score })).data,
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["proposals"] }); qc.invalidateQueries({ queryKey: ["bids"] }); } });
}
