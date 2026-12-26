// The main views with the real car data. Nothing here depends on which cars the sheet holds or what they cost.
const { test, expect } = require("@playwright/test");
const { watchErrors, open, keys, choose, cars, dollars } = require("./helpers");

let errors;
test.beforeEach(({ page }) => { errors = watchErrors(page); });
test.afterEach(() => expect(errors, "script errors on the page").toEqual([]));

test("the page shows one card per car", async ({ page }) => {
  await open(page);
  const all = await cars(page);
  expect(all.length).toBeGreaterThan(0);
  await expect(page.locator("#sections .card")).toHaveCount(all.length);
  await expect(page.locator("#count")).toHaveText(new RegExp(`^${all.length} of ${all.length} cars`));
  await expect(page.locator("h1.wordmark")).toContainText("Driver Decider");
  await expect(page.locator("#credits li").first()).toBeAttached();
  // every card's photo loads
  const broken = await page.locator("#sections .card img.shot").evaluateAll(async (imgs) => {
    await Promise.all(imgs.map((i) => (i.complete ? null : new Promise((r) => { i.onload = i.onerror = r; }))));
    return imgs.filter((i) => !i.naturalWidth).map((i) => i.getAttribute("src"));
  });
  expect(broken).toEqual([]);
});

test("By year shows one card per model year and is remembered", async ({ page }) => {
  await open(page);
  const all = await cars(page);
  const years = all.reduce((n, c) => n + new Set(c.rows.map((r) => r.Year)).size, 0);
  await page.locator('#view [data-view="year"]').click();
  await expect(page.locator("#sections .card")).toHaveCount(years);
  await expect(page.locator("#count")).toContainText("model years");
  await page.reload();
  await expect(page.locator('#view [data-view="year"]')).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator("#sections .card")).toHaveCount(years);
});

test("the price cap hides cars over it", async ({ page }) => {
  await open(page);
  const caps = await page.locator("#max option").evaluateAll((o) => o.map((x) => x.value).filter(Boolean).map(Number));
  const cap = Math.min(...caps);
  await choose(page, "max", String(cap));
  const all = await cars(page);
  const under = all.filter((c) => c.rows.some((r) => r["KBB private party $"] <= cap)).length;
  await expect(page.locator(".sect:not(.gone) .card")).toHaveCount(under);
  for (const p of await page.locator(".sect:not(.gone) .card .price").allTextContents()) {
    expect(Math.max(...dollars(p))).toBeLessThanOrEqual(cap);
  }
  if (under < all.length) await expect(page.locator("#count")).toContainText("Clear filters");
});

for (const [sort, label] of [["price", "Cheapest"], ["cost", "Lowest 5-year cost"]]) {
  test(`sorting by ${label} puts the lowest first`, async ({ page }) => {
    await open(page);
    await choose(page, "sort", sort);
    const all = await cars(page);
    const k = sort === "price" ? "KBB private party $" : "5-year cost $";
    const low = Object.fromEntries(all.map((c) => [c.id, Math.min(...c.rows.map((r) => r[k]))]));
    for (const sect of ["hl", "rest"]) {
      const order = (await keys(page, sect)).map((id) => low[id]);
      expect(order).toEqual([...order].sort((a, b) => a - b));
    }
  });
}

test("every filter choice leaves the page working", async ({ page }) => {
  await open(page);
  for (const id of ["type", "drive", "fuel", "safe", "rel", "sort", "max"]) {
    const values = await page.locator(`#${id} option`).evaluateAll((o) => o.map((x) => x.value));
    for (const v of values) {
      await choose(page, id, v);
      // either cars or the "No cars match" message
      const shown = await page.locator(".sect:not(.gone) .card").count();
      await expect(page.locator("#empty")).toBeVisible({ visible: shown === 0 });
    }
    await choose(page, id, values[0]);
  }
});

test("a car opens with its details, and Back closes it", async ({ page }) => {
  await open(page);
  const first = page.locator("#sections .card").first();
  const id = await first.getAttribute("data-id");
  await first.locator(".poster").click();
  const dlg = page.locator("#detail");
  await expect(dlg).toBeVisible();
  await expect(page).toHaveURL(new RegExp(`[?&]car=${id}(&|$)`));
  await expect(dlg.locator("#dTitle")).not.toBeEmpty();
  for (const label of ["Price", "5-year cost", "Insurance", "Est. miles", "MPG", "Safety level", "Reliability"]) {
    await expect(dlg.locator("dt", { hasText: new RegExp(`^${label.replace(/[.]/g, "\\.")}`) }).first()).toBeAttached();
  }
  await expect(dlg.locator(".links a").first()).toBeAttached();
  await page.goBack();
  await expect(dlg).toBeHidden();
  await expect(page).not.toHaveURL(/[?&]car=/);
  // the close button and Esc close it too
  await first.locator(".poster").click();
  await dlg.locator("#dClose").click();
  await expect(dlg).toBeHidden();
  await first.locator(".poster").click();
  await page.keyboard.press("Escape");
  await expect(dlg).toBeHidden();
  await expect(page).not.toHaveURL(/[?&]car=/);
});

test("selecting text in an open car and letting go beside it keeps the car open", async ({ page }) => {
  await page.setViewportSize({ width: 1080, height: 800 }); // on a phone the car leaves no room beside it
  await open(page);
  await page.locator("#sections .card .poster").first().click();
  const dlg = page.locator("#detail");
  await expect(dlg).toBeVisible();
  const box = await dlg.boundingBox(), title = await dlg.locator("#dTitle").boundingBox(), y = title.y + title.height / 2;
  await page.mouse.move(title.x + 5, y);
  await page.mouse.down();
  await page.mouse.move(box.x - 40, y, { steps: 5 });
  await page.mouse.up();
  await page.waitForTimeout(100);
  await expect(dlg).toBeVisible();
  // a click that starts beside the car still closes it
  await page.mouse.click(box.x - 40, y);
  await expect(dlg).toBeHidden();
});

test("a link to a car opens that car and version", async ({ page }) => {
  await open(page);
  const all = await cars(page);
  const c = all.find((x) => x.rows.length > 1) || all[0];
  await page.locator(`.card[data-id="${c.id}"] .poster`).click();
  const tabs = page.locator("#detail [data-vi]");
  if (await tabs.count()) await tabs.last().click();
  const url = page.url();
  expect(url).toContain("car=" + c.id);
  const pressed = c.rows.length > 1 ? await page.locator('#detail [data-vi][aria-pressed="true"]').getAttribute("data-vi") : null;
  const other = await page.context().newPage();
  await other.goto(url);
  await expect(other.locator("#detail")).toBeVisible();
  await expect(other.locator("#dTitle")).toHaveText(c.title);
  if (pressed != null) await expect(other.locator('#detail [data-vi][aria-pressed="true"]')).toHaveAttribute("data-vi", pressed);
  // a link to a car is not a shared view
  await expect(other.locator("#shared")).toBeHidden();
});
