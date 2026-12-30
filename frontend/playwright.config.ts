import { randomBytes } from "node:crypto";
import { fileURLToPath } from "node:url";
import { defineConfig } from "@playwright/test";

const python = process.env.VELORA_PYTHON ?? fileURLToPath(new URL(
  process.platform === "win32" ? "../.venv/Scripts/python.exe" : "../.venv/bin/python", import.meta.url,
));
const apiPort = process.env.M5A_API_PORT ?? "8782";
const webPort = process.env.M5A_WEB_PORT ?? "4178";
const apiOrigin = `http://127.0.0.1:${apiPort}`;
const baseURL = `http://127.0.0.1:${webPort}`;
for (const name of ["M5A_CA_TOKEN", "M5A_OTHER_CA_TOKEN", "M5A_CLIENT_TOKEN"]) {
  process.env[name] ??= randomBytes(30).toString("hex");
}
process.env.M5A_API_PORT = apiPort;
process.env.VELORA_PYTHON = python;

export default defineConfig({
  testDir: "tests",
  globalSetup: "./tests/setup.ts",
  fullyParallel: false,
  workers: 1,
  reporter: "list",
  timeout: 30_000,
  use: {
    baseURL,
    browserName: "chromium",
    viewport: { width: 1440, height: 1000 },
    launchOptions: { executablePath: process.env.VELORA_TEST_BROWSER },
  },
  webServer: [
    { command: `"${python}" tests/server.py`, url: `${apiOrigin}/health`, reuseExistingServer: false, timeout: 30_000 },
    { command: `node node_modules/vite/bin/vite.js --host 127.0.0.1 --port ${webPort} --strictPort`, url: baseURL,
      reuseExistingServer: false, env: { VELORA_FRONTEND_API_ORIGIN: apiOrigin }, timeout: 30_000 },
  ],
});
