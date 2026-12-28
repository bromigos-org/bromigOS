// Headless Chromium against the fixture build (npm run build:fixtures), served as the server
// serves it (tests/serve.mjs). Nothing opens on the desktop: there is no headed project.
import { defineConfig, devices } from "@playwright/test";
import { PATIENCE } from "./tests/patience";
import { PLAIN_ARGS } from "./tests/webgl";

const port = Number(process.env.PORT ?? 4317);
export default defineConfig({
  testDir: "tests",
  globalSetup: "./tests/renderer.ts",
  fullyParallel: true,
  timeout: 60_000 * PATIENCE,
  expect: { timeout: 5_000 * PATIENCE },
  // the specs that draw holograms (tests/webgl.ts) draw them on a software renderer in CI: a few workers at a time
  workers: process.env.CI ? 2 : 6,
  forbidOnly: !!process.env.CI,
  retries: 0,
  reporter: process.env.CI ? [["list"], ["./tests/say-failures.ts"], ["html", { open: "never" }]] : "list",
  use: {
    baseURL: `http://127.0.0.1:${port}`,
    headless: true,
    timezoneId: "America/Los_Angeles",
    locale: "en-US",
    trace: "retain-on-failure",
    // WebGL is off unless a spec asks for it (tests/webgl.ts): on a software renderer each hologram costs seconds
    launchOptions: { args: PLAIN_ARGS },
  },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"], viewport: { width: 1280, height: 900 } } },
    { name: "phone", use: { ...devices["Desktop Chrome"], viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true } },
  ],
  webServer: { command: `node tests/serve.mjs ${port}`, url: `http://127.0.0.1:${port}/`, reuseExistingServer: !process.env.CI },
});
