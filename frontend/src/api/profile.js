import { useMutation } from "@tanstack/react-query";
import { api } from "../lib/apiClient.js";

export function useUpdateProfile() {
  return useMutation({ mutationFn: async (payload) => (await api.patch("/auth/profile/", payload,
    payload instanceof FormData ? { headers: { "Content-Type": "multipart/form-data" } } : undefined)).data });
}

export function useChangePassword() {
  return useMutation({ mutationFn: async (payload) => (await api.post("/auth/change-password/", payload)).data });
}
