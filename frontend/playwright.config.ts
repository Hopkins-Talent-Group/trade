import path from "node:path";
import { defineConfig } from "@playwright/test";

const frontend = "http://127.0.0.1:13000";
const backend = "http://127.0.0.1:18000";

export default defineConfig({
  testDir: "./e2e",
  forbidOnly: !!process.env.CI,
  workers: 1,
  use: { baseURL: frontend, browserName: "chromium" },
  webServer: [
    {
      command: "python e2e/serve_api.py",
      env: { PYTHONPATH: path.resolve(__dirname, "../backend") },
      url: backend + "/api/v1/health",
    },
    {
      command: "npm run start -- --hostname 127.0.0.1 --port 13000",
      env: { BACKEND_ORIGIN: backend },
      url: frontend,
    },
  ],
});
