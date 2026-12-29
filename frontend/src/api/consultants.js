import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../lib/apiClient.js";

// Directory of registered Consultant organisations (GET /consultants/).
//
// Unlike every other hook in this folder the rows are *other* tenants, not the
// caller's own — this is the lookup a Client uses to appoint a Consultant to a
// project. `params.search` hits the server-side SearchFilter (name, contact
// email, address); `params.page_size` is capped at 100 by DefaultPagination.
export function useConsultants(params = {}) {
  return useQuery({
    queryKey: ["consultants", params],
    queryFn: async () => (await api.get("/consultants/", { params })).data,
    // The directory changes rarely; don't refetch it on every modal open.
    staleTime: 5 * 60 * 1000,
  });
}

// The signed-in Consultant's own profile (GET /consultants/me/), including the
// CV / experience / license upload URLs.
export function useMyConsultantProfile() {
  return useQuery({
    queryKey: ["consultant-profile", "me"],
    queryFn: async () => (await api.get("/consultants/me/")).data,
  });
}

// Update the Consultant's own profile. `payload` is a FormData so file fields
// can be attached alongside the text fields.
export function useUpdateConsultantProfile() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (payload) => (await api.patch("/consultants/me/", payload)).data,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["consultant-profile", "me"] });
      queryClient.invalidateQueries({ queryKey: ["consultants"] });
    },
  });
}
