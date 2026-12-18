import { defineConfig } from "@playwright/test";
export default defineConfig({
  workers: 1,
  use: {
    baseURL: "http://127.0.0.1:15185",
    channel: process.env.PW_CHANNEL || "chrome",
  },
  webServer: [
    {
      command:
        "npm run dev -- --host 127.0.0.1 --port 15185 --strictPort --bypass-lock",
      url: "http://127.0.0.1:15185",
      env: { VITE_API_BASE_URL: "http://127.0.0.1:18015" },
    },
    {
      cwd: "..",
      command:
        (process.platform === "win32"
          ? ".venv\\Scripts\\python.exe"
          : ".venv/bin/python") + " -m uvicorn api:app --port 18015",
      url: "http://127.0.0.1:18015/health",
      env: {
        CORS_ORIGINS: "http://127.0.0.1:15185",
        GEMINI_API_KEY: "test-only",
        TRIAGE_RATE_LIMIT: "1",
        TRIAGE_DAILY_LIMIT: "100",
      },
    },
  ],
});
