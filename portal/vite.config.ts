import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// The portal and the backend share one origin: the dev server forwards API calls, the
// health check and the Telegram webhook to the backend, so the session cookie is
// first-party. In production a Render static-site rewrite does the same (ticket 12).
const backend = process.env.BACKEND_URL ?? "http://localhost:8000";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    host: true,
    port: 5173,
    // Reached through the dev tunnel's domain (the Login Widget only works on the
    // domain registered with @BotFather). Dev server only.
    allowedHosts: true,
    proxy: {
      "/api": backend,
      "/health": backend,
      "/telegram": backend,
      "/tick": backend,
    },
  },
});
