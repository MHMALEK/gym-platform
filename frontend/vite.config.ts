import { defineConfig, loadEnv, type Plugin } from "vite";
import react from "@vitejs/plugin-react";

/**
 * Production builds must use real sign-in. Dev auth lets anyone act as the
 * shared dev coach, so it is only allowed when explicitly opted in (public demo).
 */
function refuseDevAuthInProduction(mode: string): Plugin {
  return {
    name: "refuse-dev-auth-in-production",
    apply: "build",
    configResolved() {
      const env = loadEnv(mode, process.cwd(), "VITE_");
      if (mode === "production" && env.VITE_DEV_AUTH === "true" && env.VITE_ALLOW_DEV_AUTH !== "true") {
        throw new Error(
          "VITE_DEV_AUTH=true in a production build. Use Supabase sign-in, or set VITE_ALLOW_DEV_AUTH=true for the public demo only.",
        );
      }
    },
  };
}

export default defineConfig(({ mode }) => ({
  plugins: [react(), refuseDevAuthInProduction(mode)],
  build: {
    // Vite 8 raised its default to browsers from 2023+. Keep supporting the older
    // phones that Vite 5 builds did.
    target: ["es2020", "edge88", "firefox78", "chrome87", "safari14"],
  },
  server: {
    port: 5173,
    /** Avoid stale HTML/JS when switching branches or ports during local dev. */
    strictPort: false,
    headers: {
      "Cache-Control": "no-store",
    },
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8000",
        changeOrigin: true,
      },
      "/uploads": {
        target: "http://127.0.0.1:8000",
        changeOrigin: true,
      },
    },
  },
  preview: {
    port: 4173,
    strictPort: false,
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8000",
        changeOrigin: true,
      },
      "/uploads": {
        target: "http://127.0.0.1:8000",
        changeOrigin: true,
      },
    },
  },
}));
