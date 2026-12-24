// Browser tests for the page (tests/e2e). Run with: npx playwright test
// The site is built from web/page.html into a temporary folder and served from there (tests/serve.py).
const { defineConfig, devices } = require("@playwright/test");

const PORT = 4173;
module.exports = defineConfig({
  testDir: "tests/e2e",
  timeout: 30_000,
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["github"], ["list"]] : "list",
  use: {
    baseURL: `http://127.0.0.1:${PORT}/`,
    // the offline service worker would serve old copies between tests
    serviceWorkers: "block",
    trace: "off",
    screenshot: "only-on-failure",
  },
  projects: [
    // the main layout target, with the filters folded away as on a phone
    { name: "iphone", use: { ...devices["iPhone 13 Mini"], browserName: "chromium" } },
    { name: "desktop", use: { browserName: "chromium", viewport: { width: 1280, height: 800 } } },
  ],
  webServer: {
    command: `python3 tests/serve.py ${PORT}`,
    url: `http://127.0.0.1:${PORT}/`,
    reuseExistingServer: !process.env.CI,
    timeout: 30_000,
  },
});
