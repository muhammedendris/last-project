import { createContext, useContext, useEffect, useState, useCallback } from "react";
import { api } from "../lib/apiClient.js";
import { queryClient } from "../lib/queryClient.js";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  // On mount, try to resolve the current session via the cookie.
  const refreshUser = useCallback(async () => {
    try {
      const { data } = await api.get("/auth/me/");
      setUser(data);
      return data;
    } catch {
      setUser(null);
      return null;
    }
  }, []);

  useEffect(() => {
    (async () => {
      await refreshUser();
      setLoading(false);
    })();
  }, [refreshUser]);

  const login = useCallback(async (email, password) => {
    // Single-step sign-in: the server verifies the password and immediately
    // issues the JWT cookies, returning { user, access }.
    const { data } = await api.post("/auth/login/", { email, password });
    queryClient.clear();
    setUser(data.user);
    return data.user;
  }, []);

  const logout = useCallback(async () => {
    try {
      await api.post("/auth/logout/");
    } catch {
      // ignore — cookies are cleared server-side regardless
    }
    setUser(null);
    queryClient.clear();
  }, []);

  const value = { user, loading, login, logout, refreshUser, setUser };
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within an AuthProvider");
  return ctx;
}
