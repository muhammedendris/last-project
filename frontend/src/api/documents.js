import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "../lib/apiClient.js";

export function useDocuments(params = {}) {
  return useQuery({
    queryKey: ["documents", params],
    queryFn: async () => (await api.get("/documents/", { params })).data,
  });
}

export function useUploadDocument() {
  const qc = useQueryClient();
  return useMutation({
    // Multipart upload — pass a FormData (file + project + title + doc_type).
    mutationFn: async (formData) =>
      (
        await api.post("/documents/", formData, {
          headers: { "Content-Type": "multipart/form-data" },
        })
      ).data,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["documents"] }),
  });
}
