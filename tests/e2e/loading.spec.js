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

test.describe("offline", () => {
  test.use({ serviceWorkers: "allow" });
  test("the fonts are saved for offline use, and the old Google Fonts copy is dropped", async ({ page, baseURL }) => {
    // the site at an address of its own that can go away: Playwright's own offline switch also stops the offline worker
    // from answering in WebKit
    const site = http.createServer((req, res) => http.get(new URL(req.url, baseURL), (r) => { res.writeHead(r.statusCode, r.headers); r.pipe(res); }));
    await new Promise((ready) => site.listen(0, "127.0.0.1", ready));
    try {
      const address = `http://127.0.0.1:${site.address().port}/`;
      // what a browser that visited before this change still holds
      await page.addInitScript(() => { if (!sessionStorage.getItem("seeded")) { sessionStorage.setItem("seeded", "1"); window.caches?.open("dd-fonts"); } });
      await page.goto(address);
      await expect.poll(() => page.evaluate(async () => !!navigator.serviceWorker.controller && !(await caches.has("dd-fonts")))).toBe(true);
      expect(await page.evaluate(async (files) => (await Promise.all(files.map((f) => caches.match(f)))).map((r) => !!r?.ok), FONTS)).toEqual([true, true]);
      site.closeAllConnections();
      await new Promise((closed) => site.close(closed));
      await page.reload();
      await expect(page.locator("#sections .card").first()).toBeVisible();
      await expect.poll(() => loadedFonts(page)).toEqual(["Instrument Sans", "League Gothic"]);
    } finally { site.closeAllConnections(); site.close(); }
  });
});
