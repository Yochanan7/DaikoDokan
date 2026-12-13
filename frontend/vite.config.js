import process from "node:process";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

const djangoOrigin = process.env.DAIKO_DJANGO_ORIGIN || "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react()],

  // Forward local API requests to the Django development server.
  server: {
    // The development origin is loopback-only; production pairing uses an explicit HTTPS origin.
    host: "127.0.0.1",
    port: 5173,
    strictPort: true,
    proxy: {
      "/api": {
        target: djangoOrigin,
        changeOrigin: true,
      },
    },
  },
});