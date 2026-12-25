import react from "@vitejs/plugin-react";
import { defineConfig, loadEnv } from "vite";

// In development, Vite forwards /api/* to the FastAPI backend, so the browser
// talks to a single origin and the API needs no CORS configuration.
// Backend address: VITE_API_TARGET in frontend/.env.local (default http://127.0.0.1:8000).
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, ".", "");
  return {
    plugins: [react()],
    server: {
      port: 5173,
      proxy: {
        "/api": { target: env.VITE_API_TARGET || "http://127.0.0.1:8000", changeOrigin: true },
      },
    },
  };
});
