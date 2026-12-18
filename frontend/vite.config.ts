import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "VITE_");
  const target = (env.VITE_API_BASE_URL || "http://127.0.0.1:8000").replace(
    /^http:\/\/localhost:/,
    "http://127.0.0.1:",
  );
  return {
    plugins: [react(), tailwindcss()],
    server: {
      proxy: {
        "^/api/(health|triage)$": {
          target,
          changeOrigin: true,
          rewrite: (path) => path.slice(4),
        },
      },
    },
  };
});
