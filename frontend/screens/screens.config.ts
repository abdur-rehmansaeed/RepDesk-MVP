import { defineConfig } from "@playwright/test";

// Photographs every screen, to compare before and after a redesign. Not part of `npx playwright test`.
// Run in frontend/, with the API, worker and web app running:  npx playwright test -c screens/screens.config.ts
// Another folder in docs/reports:  $env:SCREENS = "14-screens"
// Needs Playwright's own browser once:  npx playwright install chromium --only-shell
export default defineConfig({
  testDir: ".",
  testMatch: "screens.ts",
  timeout: 600_000,
  expect: { timeout: 30_000 },
  fullyParallel: true,
  workers: 3,
  // The booking comes last, so it is never in the pictures of the other roles.
  projects: [
    { name: "pages", grepInvert: /booked session/ },
    { name: "booking", grep: /booked session/, dependencies: ["pages"] },
  ],
  reporter: "list",
  outputDir: "../node_modules/.cache/screens",
  use: { actionTimeout: 20_000, baseURL: "http://localhost:3000", viewport: { width: 375, height: 812 } },
});
