import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Dev server proxies /api → local FastAPI so the SPA needs no CORS juggling.
// API_TARGET overrides the backend (e.g. to run against an alternate port).
const apiTarget = process.env.API_TARGET || "http://localhost:8000";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: apiTarget,
        changeOrigin: true,
      },
    },
  },
});
