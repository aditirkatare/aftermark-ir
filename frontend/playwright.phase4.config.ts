import { defineConfig } from "@playwright/test";
import replay from "./playwright.replay.config";
export default defineConfig({
  ...replay,
  testMatch: "phase4.journey.ts",
  outputDir: "../reports/phase4/journey-results",
  use: { ...replay.use, viewport: { width: 1366, height: 768 } },
  webServer: [
    { command: "..\\backend\\.venv\\Scripts\\python.exe -m uvicorn phase4_server:app --app-dir ../backend/tests --host 127.0.0.1 --port 8011",
      url: "http://127.0.0.1:8011/health", reuseExistingServer: false },
    ...(Array.isArray(replay.webServer) ? replay.webServer.slice(1) : []),
  ],
});
