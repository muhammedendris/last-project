import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Vite dev server proxies nothing — the SPA talks to the API at
// VITE_API_BASE_URL with credentials (cookies) enabled.
export default defineConfig({
  plugins: [react()],
  server: {
    host: true,
    port: 5173,
  },
});
