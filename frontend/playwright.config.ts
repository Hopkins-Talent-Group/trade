import path from "node:path";
import { createPrivateKey, createPublicKey, generateKeyPairSync } from "node:crypto";
import { defineConfig } from "@playwright/test";

const frontend = "http://127.0.0.1:13000";
const backend = "http://127.0.0.1:18000";

// A fresh Google stand-in for this run. The application only sees its public key.
process.env.TRADE_E2E_SIGNING_KEY ??= generateKeyPairSync("rsa", { modulusLength: 2048 })
  .privateKey.export({ format: "pem", type: "pkcs8" }).toString();
const publicKey = createPublicKey(createPrivateKey(process.env.TRADE_E2E_SIGNING_KEY)).export({ format: "jwk" });

export default defineConfig({
  testDir: "./e2e",
  forbidOnly: !!process.env.CI,
  workers: 1,
  use: { baseURL: frontend, browserName: "chromium" },
  webServer: [
    {
      command: "python e2e/serve_api.py",
      env: {
        PYTHONPATH: [path.resolve(__dirname, "../backend"), process.env.PYTHONPATH].filter(Boolean).join(path.delimiter),
        AUTH_FRONTEND_ORIGIN: frontend,
        LOCAL_TEST_ADMIN_PASSWORD: "admin",
        TRADE_E2E_PUBLIC_JWK: JSON.stringify({ ...publicKey, kid: "local-fixture", alg: "RS256", use: "sig" }),
      },
      url: backend + "/api/v1/health",
    },
    {
      command: "npm run start -- --hostname 127.0.0.1 --port 13000",
      env: { BACKEND_ORIGIN: backend },
      url: frontend,
    },
  ],
});
