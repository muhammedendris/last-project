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
