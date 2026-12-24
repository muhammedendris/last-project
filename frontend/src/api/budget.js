import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "../lib/apiClient.js";

export function useExpenses(params = {}) {
  return useQuery({
    queryKey: ["expenses", params],
    queryFn: async () => (await api.get("/budget/expenses/", { params })).data,
  });
}

export function useBudgetPlans(params = {}) {
  return useQuery({
    queryKey: ["budget-plans", params],
    queryFn: async () => (await api.get("/budget/plans/", { params })).data,
  });
}

export function useCreateExpense() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (payload) => {
      // Receipts are sent as multipart/form-data; plain expenses as JSON.
      const isForm = typeof FormData !== "undefined" && payload instanceof FormData;
      const config = isForm ? { headers: { "Content-Type": "multipart/form-data" } } : undefined;
      return (await api.post("/budget/expenses/", payload, config)).data;
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["expenses"] });
      qc.invalidateQueries({ queryKey: ["budget-plans"] });
      qc.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });
}

export function useExpenseReview(action) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, ...payload }) =>
      (await api.post(`/budget/expenses/${id}/${action}/`, payload)).data,
    onSuccess: () => {
      ["expenses", "budget-plans", "dashboard", "notifications"].forEach((key) =>
        qc.invalidateQueries({ queryKey: [key] })
      );
    },
  });
}

export function useBudgetMutation(resource, action = "save") {
  const qc = useQueryClient();
  return useMutation({ mutationFn: async ({ id, ...payload }) => {
    const path = `/budget/${resource}/${id ? `${id}/` : ""}`;
    if (action === "approve") return (await api.post(`${path}approve/`)).data;
    return (await (id ? api.patch(path, payload) : api.post(path, payload))).data;
  }, onSuccess: () => { ["budget-plans", "project", "projects", "dashboard"].forEach((key) => qc.invalidateQueries({ queryKey: [key] })); } });
}
