// Shared links: the address carries the whole view, and someone else's view never changes what this browser saved
// until "Save as mine".
const { test, expect } = require("@playwright/test");
const { KEY, watchErrors, open, keys, saved, choose } = require("./helpers");

let errors;
test.beforeEach(({ page }) => { errors = watchErrors(page); });
test.afterEach(() => expect(errors, "script errors on the page").toEqual([]));

// a view made in another browser: one car picked, one banished, sorted by price
async function sharedLink(browser) {
  const ctx = await browser.newContext();
  const p = await ctx.newPage();
  await open(p);
  const [pick, ban] = await keys(p, "rest");
  await p.locator(`.card[data-id="${pick}"] [data-hl]`).click();
  await p.locator(`.card[data-id="${ban}"] [data-ban]`).click();
  await choose(p, "sort", "price");
  await expect(p).toHaveURL(/[?&]s=price/);
  const url = new URL(p.url());
  const hl = await keys(p, "hl");
  await ctx.close();
  return { url: url.pathname + url.search, pick, ban, hl };
}

test("the address follows the page", async ({ page }) => {
  await open(page);
  const [id] = await keys(page, "rest");
  await page.locator(`.card[data-id="${id}"] [data-hl]`).click();
  await expect(page).toHaveURL(new RegExp(`[?&]h=[^&]*${id}`));
  await page.locator('#view [data-view="year"]').click();
  await expect(page).toHaveURL(/[?&]v=year/);
  await page.locator('#view [data-view="model"]').click();
  await expect(page).not.toHaveURL(/[?&]v=/);
});

test("reloading your own page is not a shared view", async ({ page }) => {
  await open(page);
  const [id] = await keys(page, "rest");
  await page.locator(`.card[data-id="${id}"] [data-hl]`).click();
  await expect(page).toHaveURL(/[?&]h=/);
  await page.reload();
  await expect(page.locator("#shared")).toBeHidden();
  expect(await keys(page, "hl")).toContain(id);
});

test("reloading your own page is not a shared view after another tab was used", async ({ page }) => {
  await open(page);
  const other = await page.context().newPage();
  await open(other);
  await page.locator('#view [data-view="year"]').click();
  await expect(page).toHaveURL(/[?&]v=year/);
  await choose(other, "sort", "price");
  await expect(other).toHaveURL(/[?&]s=price/);
  await page.reload();
  await expect(page.locator("#sections .card").first()).toBeAttached();
  await expect(page.locator("#shared")).toBeHidden();
});

test("a shared view in one tab and your own list in another stay apart", async ({ page, browser }) => {
  const link = await sharedLink(browser);
  await open(page);
  const view = await page.context().newPage();
  await view.goto(link.url);
  await expect(view.locator("#shared")).toBeVisible();
  // this browser's first pick is made while the shared view is open
  const mine = (await keys(page, "rest")).find((x) => x !== link.pick && x !== link.ban);
  await page.locator(`.card[data-id="${mine}"] [data-hl]`).click();
  const own = await saved(page);
  await view.waitForTimeout(200);
  expect((await keys(view, "hl")).sort()).toEqual([...link.hl].sort());
  await view.locator(`.card[data-id="${mine}"] [data-hl]`).click();
  await expect(view.locator("#shared")).toContainText("not saved yet");
  expect(await saved(page)).toEqual(own);
});

test("a visitor with saved picks sees the shared view, and keeps their own until Save as mine", async ({ page, browser }) => {
  const s = await sharedLink(browser);
  // this visitor has picks of their own
  await open(page);
  const mine = (await keys(page, "rest")).filter((x) => x !== s.pick && x !== s.ban)[0];
  await page.locator(`.card[data-id="${mine}"] [data-hl]`).click();
  const before = await page.evaluate(() => JSON.stringify(Object.entries(localStorage).filter(([k]) => !k.endsWith(".q") && !k.endsWith(".qs")).sort()));

  await page.goto(s.url);
  await expect(page.locator("#shared")).toBeVisible();
  await expect(page.locator("#shmine")).toHaveText("Use my own");
  expect((await keys(page, "hl")).sort()).toEqual(s.hl.sort());
  expect(await keys(page, "gone")).toContain(`${s.ban}`);
  await expect(page.locator("#sort")).toHaveValue("price");
  const own = () => page.evaluate(() => JSON.stringify(Object.entries(localStorage).filter(([k]) => !k.endsWith(".q") && !k.endsWith(".qs")).sort()));
  expect(await own()).toBe(before);

  // a change here is not saved yet
  const extra = (await keys(page, "rest"))[0];
  await page.locator(`.card[data-id="${extra}"] [data-hl]`).click();
  await expect(page.locator("#shared")).toContainText("not saved yet");
  expect(await own()).toBe(before);

  // a reload of the shared link is still the shared view
  await page.goto(s.url);
  await expect(page.locator("#shared")).toBeVisible();
  expect(await own()).toBe(before);

  await page.locator(`.card[data-id="${extra}"] [data-hl]`).click();
  await page.locator("#shsave").click();
  await expect(page.locator("#shared")).toBeHidden();
  expect((await saved(page)).hl.sort()).toEqual([...s.hl, extra].sort());
  expect((await saved(page)).ban).toEqual([`${s.ban}`]);
  await page.reload();
  await expect(page.locator("#shared")).toBeHidden();
  expect(await keys(page, "hl")).toContain(extra);
});

test("Use my own goes back to this browser's view", async ({ page, browser }) => {
  const s = await sharedLink(browser);
  await open(page);
  const mine = (await keys(page, "rest")).filter((x) => x !== s.pick)[0];
  await page.locator(`.card[data-id="${mine}"] [data-hl]`).click();
  await page.goto(s.url);
  await expect(page.locator("#shared")).toBeVisible();
  await page.locator("#shmine").click();
  await expect(page.locator("#shared")).toBeHidden();
  await expect(page.locator("#sections .card").first()).toBeAttached();
  expect(await keys(page, "hl")).toContain(mine);
  expect(await keys(page, "hl")).not.toContain(s.pick);
  expect((await saved(page)).ban).toEqual([]);
});

test("a first-time visitor keeps the shared view once they change something", async ({ page, browser }) => {
  const s = await sharedLink(browser);
  await page.goto(s.url);
  await expect(page.locator("#shared")).toBeVisible();
  await expect(page.locator("#shmine")).toHaveText("Start fresh");
  expect(await saved(page)).toBeNull();
  const extra = (await keys(page, "rest"))[0];
  await page.locator(`.card[data-id="${extra}"] [data-hl]`).click();
  await expect(page.locator("#shared")).toBeHidden();
  expect((await saved(page)).hl.sort()).toEqual([...s.hl, extra].sort());
  await page.reload();
  await expect(page.locator("#shared")).toBeHidden();
});

test("tracking tags in a link are ignored", async ({ page }) => {
  await open(page, "?utm_source=messages&fbclid=abc123");
  await expect(page.locator("#shared")).toBeHidden();
  expect(await saved(page)).toBeNull();
});

test("a link that only says what is folded open is not a shared view", async ({ page }) => {
  // what a phone's address says after Show filters, and any address while a cost breakdown is open
  await open(page);
  const [id] = await keys(page, "rest");
  await page.locator(`.card[data-id="${id}"] [data-hl]`).click();
  for (const q of ["?fl=0", "?fl=1", "?b=1"]) {
    await open(page, q);
    await expect(page.locator("#shared"), q).toBeHidden();
    expect(await keys(page, "hl"), q).toContain(id);
  }
  // a car sent with its breakdown open still opens that way
  await open(page, `?b=1&car=${id}`);
  await expect(page.locator("#shared")).toBeHidden();
  await expect(page.locator("#detail .costbody")).toBeVisible();
});

test("a mistyped link falls back to the defaults", async ({ page }) => {
  await open(page, "?s=bogus&p=123&v=sideways&t=Spaceship&h=nosuchcar");
  await expect(page.locator("#shared")).toBeVisible();
  await expect(page.locator("#sort")).toHaveValue("cost");
  await expect(page.locator("#max")).toHaveValue("");
  await expect(page.locator("#type")).toHaveValue("");
  await expect(page.locator('#view [data-view="model"]')).toHaveAttribute("aria-pressed", "true");
  const n = await page.evaluate(() => window.CARS.length);
  await expect(page.locator("#sections .card")).toHaveCount(n);
});

test("a link to a car that is gone opens the list", async ({ page }) => {
  await open(page, "?car=nosuchcar&vi=1999.x");
  await expect(page.locator("#detail")).toBeHidden();
  await expect(page.locator("#shared")).toBeHidden();
});

test("the wordmark returns to the starting view and keeps picks", async ({ page }) => {
  await open(page);
  const [id] = await keys(page, "rest");
  await page.locator(`.card[data-id="${id}"] [data-hl]`).click();
  await page.locator('#view [data-view="year"]').click();
  await page.locator("#home").click();
  await expect(page.locator('#view [data-view="model"]')).toHaveAttribute("aria-pressed", "true");
  expect(await keys(page, "hl")).toContain(id);
  expect(await page.evaluate((k) => localStorage.getItem(k), KEY)).toContain(id);
});
