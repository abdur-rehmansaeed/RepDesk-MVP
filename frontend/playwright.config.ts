import { defineConfig } from "@playwright/test";

// Browser tests at phone width, in Playwright's own browser.
// They need the API, worker and web app running, and the test accounts (see docs/setup.md).
// Needs that browser once:  npx playwright install chromium --only-shell
export default defineConfig({
  testDir: "e2e",
  timeout: 80_000,
  expect: { timeout: 15_000 },
  fullyParallel: true,
  workers: 3,
  reporter: "list",
  outputDir: "node_modules/.cache/playwright",
  use: {
    actionTimeout: 15_000,
    baseURL: "http://localhost:3000",
    viewport: { width: 375, height: 812 },
    screenshot: "only-on-failure",
  },
});
