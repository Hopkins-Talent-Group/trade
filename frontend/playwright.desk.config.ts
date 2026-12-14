import os from "node:os";
import { randomUUID } from "node:crypto";
import path from "node:path";
import { defineConfig } from "@playwright/test";

const port = Number(process.env.DESK_FRONTEND_PORT ?? 13051);
const frontend = `http://127.0.0.1:${port}`;
const backend = `http://127.0.0.1:${Number(process.env.DESK_API_PORT ?? 18051)}`;
process.env.DESK_TEST_DIR ??= path.join(os.tmpdir(), "desk-" + randomUUID());
const worker = {
  TRADE_WORKER_FIXTURE_DIR:
    process.env.TRADE_WORKER_FIXTURE_DIR ??
    path.resolve(__dirname, "../build/agent1-week2-ui/build/worker-fixture"),
  TRADE_WORKER_REPLAY_ROOT:
    process.env.TRADE_WORKER_REPLAY_ROOT ??
    path.resolve(__dirname, "../build/issue-43-portable-review"),
};
process.env.DESK_PREVIEW_PASSWORD ??= "desk-admin";

export default defineConfig({
  testDir: "./e2e",
  testMatch: "desk.spec.ts",
  forbidOnly: !!process.env.CI,
  workers: 1,
  use: { baseURL: frontend, browserName: "chromium" },
  webServer: [
    {
      command: "python e2e/serve_desk.py",
      env: {
        ...worker,
        PYTHONPATH: [
          path.resolve(__dirname, "../build/pr-review-deps"),
          path.resolve(__dirname, "../backend"),
          process.env.PYTHONPATH,
        ]
          .filter(Boolean)
          .join(path.delimiter),
        LOCAL_TEST_ADMIN_PASSWORD: process.env.DESK_PREVIEW_PASSWORD,
      },
      url: backend + "/api/v1/health",
    },
    {
      command: `npm run start -- --hostname 127.0.0.1 --port ${port}`,
      env: { ...worker, BACKEND_ORIGIN: backend },
      url: frontend,
    },
  ],
});
