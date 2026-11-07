import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "./tests",
  testMatch: "**/*.spec.ts",
  testIgnore: "**/replay.spec.ts",
  use: {
    baseURL: "http://127.0.0.1:5183",
    viewport: { width: 1366, height: 768 },
    browserName: "chromium",
    channel: process.env.CI ? undefined : "msedge",
  },
  webServer: [
    {
      command: "npm run dev -- --port 5183 --strictPort",
      env: { VITE_ADAPTER: "simulation" },
      url: "http://127.0.0.1:5183",
      reuseExistingServer: false,
    },
    {
      command: "npm run dev -- --port 5185 --strictPort",
      url: "http://127.0.0.1:5185",
      env: {
        VITE_ADAPTER: "http",
        VITE_API_BASE_URL: "http://127.0.0.1:5185/api",
      },
      reuseExistingServer: false,
    },
  ],
  reporter: "list",
});
