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
    // Safari's engine. This is a test build of it: close to Safari on an iPhone, not the same. It is drawn at 1x, as it
    // has no graphics card to use here and each test takes several times as long at an iPhone's 3x.
    { name: "iphone-webkit", use: { ...devices["iPhone 13 Mini"], browserName: "webkit", deviceScaleFactor: 1 } },
  ],
  webServer: {
    command: `python3 tests/serve.py ${PORT}`,
    url: `http://127.0.0.1:${PORT}/`,
    reuseExistingServer: !process.env.CI,
    timeout: 30_000,
  },
});
