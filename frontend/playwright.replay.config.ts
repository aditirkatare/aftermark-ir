import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "./tests",
  testMatch: "replay.spec.ts",
  workers: 1,
  use: {
    baseURL: "http://127.0.0.1:5176",
    browserName: "chromium",
    channel: process.env.CI ? undefined : "msedge",
  },
  webServer: [
    {
      command:
        "..\\backend\\.venv\\Scripts\\python.exe -m uvicorn app.main:app --app-dir ../backend --host 127.0.0.1 --port 8011",
      url: "http://127.0.0.1:8011/health",
      reuseExistingServer: false,
    },
    {
      command:
        "npm run dev -- --config vite.replay.config.ts --port 5176 --strictPort",
      url: "http://127.0.0.1:5176",
      reuseExistingServer: false,
      env: { VITE_ADAPTER: "http", VITE_API_BASE_URL: "/api" },
    },
  ],
  reporter: "list",
});
