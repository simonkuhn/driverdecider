// How the page loads: its fonts come from this site, nothing waits for them, and it appears in one piece.
const http = require("http");
const { test, expect } = require("@playwright/test");
const { watchErrors, open } = require("./helpers");

const FONTS = ["fonts/instrument-sans.woff2", "fonts/league-gothic.woff2"];
// "League Gothic" and "Instrument Sans", once their files are in
const loadedFonts = (page) => page.evaluate(() => [...new Set([...document.fonts].filter((f) => f.status === "loaded").map((f) => f.family.replace(/["']/g, "")))].sort());

let errors;
test.beforeEach(({ page }) => { errors = watchErrors(page); });
test.afterEach(() => expect(errors, "script errors on the page").toEqual([]));

test("the page loads from this site only, and each font file once", async ({ page, baseURL }) => {
  const asked = [];
  page.on("request", (r) => asked.push(r.url()));
  await open(page);
  await expect.poll(() => loadedFonts(page)).toEqual(["Instrument Sans", "League Gothic"]);
  await page.waitForLoadState("load");
  expect(asked.filter((u) => !u.startsWith(baseURL) && !u.startsWith("data:")), "requests to other sites").toEqual([]);
  expect(asked.filter((u) => u.includes("/fonts/")).map((u) => u.slice(baseURL.length)).sort()).toEqual(FONTS);
});

test("the page doesn't wait for the fonts", async ({ page }) => {
  const waiting = [];
  await page.route("**/fonts/**", (route) => { waiting.push(route); }); // no answer during the test
  await page.goto("./", { waitUntil: "commit" });
  await expect(page.locator("#sections .card").first()).toBeVisible();
  await expect(page.locator("h1.wordmark")).toBeVisible();
  await expect.poll(() => page.evaluate(() => performance.getEntriesByName("first-contentful-paint").length)).toBe(1);
  expect(waiting).toHaveLength(FONTS.length);
  expect(await loadedFonts(page)).toEqual([]);
  await Promise.all(waiting.map((route) => route.abort()));
});

test("nothing shows half-done while the car data is on its way", async ({ page }) => {
  let send, asked;
  const held = new Promise((r) => { send = r; }), waiting = new Promise((r) => { asked = r; });
  await page.route("**/data.js", async (route) => { asked(); await held; await route.continue(); });
  await page.goto("./", { waitUntil: "commit" });
  await waiting;
  await expect(page.locator("body")).toBeAttached();
  // the masthead, the filters (every one open until the script folds them on a phone) and the footer wait for the cars
  expect(await page.locator(".masthead, .filters, .foot").count()).toBe(0);
  send();
  await expect(page.locator("#sections .card").first()).toBeVisible();
  for (const part of [".masthead", ".filters", ".foot"]) await expect(page.locator(part)).toBeVisible();
});

test("a letter beyond the basic ones brings in the extra font files, only then", async ({ page }) => {
  await open(page);
  await expect.poll(() => loadedFonts(page)).toEqual(["Instrument Sans", "League Gothic"]);
  const extra = [];
  page.on("request", (r) => { if (r.url().includes("/fonts/")) extra.push(r.url().split("/").pop()); });
  await page.evaluate(() => document.querySelector("#sections").insertAdjacentHTML("afterbegin", '<p style="font-family: var(--display)">Škoda</p><p>Škoda</p>'));
  await expect.poll(() => [...extra].sort()).toEqual(["instrument-sans-ext.woff2", "league-gothic-ext.woff2"]);
});

// The site at an address of its own, so that a test can see what is downloaded from it and can take it away: Playwright's
// own offline switch also stops the offline worker from answering in WebKit.
async function ownAddress(baseURL) {
  const answers = [];
  const server = http.createServer((req, res) => http.get(new URL(req.url, baseURL), { headers: req.headers }, (r) => {
    answers.push({ file: req.url.slice(1), status: r.statusCode });
    res.writeHead(r.statusCode, r.headers);
    r.pipe(res);
  }));
  await new Promise((ready) => server.listen(0, "127.0.0.1", ready));
  const close = () => new Promise((closed) => { server.close(closed); server.closeAllConnections(); });
  return { address: `http://127.0.0.1:${server.address().port}/`, answers, close };
}

test.describe("offline", () => {
  test.use({ serviceWorkers: "allow" });

  test("the fonts are saved for offline use, and the old Google Fonts copy is dropped", async ({ page, baseURL }) => {
    const site = await ownAddress(baseURL);
    try {
      // what a browser that visited before this change still holds
      await page.addInitScript(() => { if (!sessionStorage.getItem("seeded")) { sessionStorage.setItem("seeded", "1"); window.caches?.open("dd-fonts"); } });
      await page.goto(site.address);
      await expect.poll(() => page.evaluate(async () => !!navigator.serviceWorker.controller && !(await caches.has("dd-fonts")))).toBe(true);
      expect(await page.evaluate(async (files) => (await Promise.all(files.map((f) => caches.match(f)))).map((r) => !!r?.ok), FONTS)).toEqual([true, true]);
      await site.close();
      await page.reload();
      await expect(page.locator("#sections .card").first()).toBeVisible();
      await expect.poll(() => loadedFonts(page)).toEqual(["Instrument Sans", "League Gothic"]);
    } finally { await site.close(); }
  });

  test("a first visit downloads each photo once, and still saves them all for offline use", async ({ playwright, browserName, baseURL }, testInfo) => {
    const site = await ownAddress(baseURL);
    // a browser with a profile on disk: without one, WebKit keeps no downloads that the offline copy could reuse
    const browser = await playwright[browserName].launchPersistentContext(testInfo.outputPath("profile"));
    try {
      const page = browser.pages()[0];
      await page.goto(site.address);
      await expect.poll(() => page.evaluate(() => !!navigator.serviceWorker.controller)).toBe(true);
      const photos = await page.locator("#sections img.shot").evaluateAll((els) => els.map((i) => new URL(i.src).pathname.slice(1)));
      expect(photos.length).toBeGreaterThan(5);
      const downloads = site.answers.filter((a) => a.status === 200 && photos.includes(a.file)).map((a) => a.file);
      expect(downloads.sort()).toEqual([...new Set(photos)].sort());
      expect(await page.evaluate(async (files) => (await Promise.all(files.map((f) => caches.match(f)))).filter((r) => r?.ok).length, photos)).toBe(photos.length);
    } finally { await browser.close(); await site.close(); }
  });
});
