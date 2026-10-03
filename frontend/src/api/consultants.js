import { useQuery } from "@tanstack/react-query";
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
