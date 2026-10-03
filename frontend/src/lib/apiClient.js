import axios from "axios";

// Base URL of the WCPMS REST API. Cookies (HTTP-only JWT) are sent with every
// request thanks to `withCredentials`, matching the backend's cookie auth.
const baseURL = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000/api/v1";

export const api = axios.create({
  baseURL,
  withCredentials: true,
  headers: { "Content-Type": "application/json" },
});

// --- Silent refresh handling ----------------------------------------------
// On a 401 we attempt a single token refresh, queueing any concurrent
// requests so they all retry after one refresh round-trip (SRS §4.13.1).
let isRefreshing = false;
let pendingQueue = [];

function flushQueue(error) {
  pendingQueue.forEach(({ resolve, reject }) => (error ? reject(error) : resolve()));
  pendingQueue = [];
}

// Endpoints that must never trigger a refresh loop.
const AUTH_BYPASS = ["/auth/login/", "/auth/refresh/", "/auth/register/"];

// Routes that render for anonymous visitors. The session probe on mount 401s for
// them, and bouncing to /login from here would make the password-reset page
// unreachable on a direct load or refresh.
const PUBLIC_PATHS = ["/", "/login", "/register", "/forgot-password"];

api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const original = error.config;
    const status = error.response?.status;
    const url = original?.url || "";

    const isBypass = AUTH_BYPASS.some((path) => url.includes(path));

    if (status === 401 && !original._retry && !isBypass) {
      if (isRefreshing) {
        // Wait for the in-flight refresh, then retry this request.
        return new Promise((resolve, reject) => {
          pendingQueue.push({ resolve, reject });
        })
          .then(() => api(original))
          .catch((err) => Promise.reject(err));
      }

      original._retry = true;
      isRefreshing = true;
      try {
        await api.post("/auth/refresh/");
        flushQueue(null);
        return api(original);
      } catch (refreshError) {
        flushQueue(refreshError);
        // Refresh failed → session is over. Redirect to login, but ONLY from a
        // protected route — public pages must not be bounced just because the
        // initial /auth/me session probe returned 401.
        if (typeof window !== "undefined" && !PUBLIC_PATHS.includes(window.location.pathname)) {
          window.location.assign("/login");
        }
        return Promise.reject(refreshError);
      } finally {
        isRefreshing = false;
      }
    }
    return Promise.reject(error);
  }
);

// Normalise the backend error envelope { error: { message, ... } } to a string.
export function errorMessage(error, fallback = "Something went wrong.") {
  return (
    error?.response?.data?.error?.message ||
    error?.response?.data?.detail ||
    error?.message ||
    fallback
  );
}
