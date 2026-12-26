// The figures the page works out, checked on the made-up cars in tests/fixtures/data.js.
const { test, expect } = require("@playwright/test");
const { watchErrors, useFixture, open, keys, choose } = require("./helpers");

let errors;
test.beforeEach(async ({ page }) => { errors = watchErrors(page); await useFixture(page); });
test.afterEach(() => expect(errors, "script errors on the page").toEqual([]));

const amounts = (page) => page.locator("#detail .costparts .amt").allTextContents();

test("the 5-year cost breakdown adds up, with and without insurance", async ({ page }) => {
  await open(page);
  await page.locator('.card[data-id="alpha"] .poster').click();
  const d = page.locator("#detail");
  await expect(d.locator('[data-vi="0"]')).toHaveAttribute("aria-pressed", "true");
  await expect(d.locator(".cost2").first()).toHaveText("$26,388without insurance");
  await expect(d.locator(".cost2").nth(1)).toHaveText("$51,388with insurance");
  await d.locator(".costtog").click();
  await expect(d.locator(".costbody")).toBeVisible();
  // price + tax + 5 years of license fee, 5 years of fuel, 5 years of repairs x 1.3, then 5 years of insurance
  expect(await amounts(page)).toEqual(["$11,188", "$10,000", "$5,200", "$25,000"]);
  await expect(d.locator("dd", { hasText: "a year" }).filter({ hasText: "Geico" })).toHaveText(/\$5,000 a year/);
  // Est. miles comes from the sheet's Priced miles
  await expect(d.locator(".facts > div", { has: page.locator("dt", { hasText: /^Est\. miles/ }) }).locator("dd")).toHaveText("100,000 KBB typical");
});

test("rounding the parts never leaves them a dollar off the total", async ({ page }) => {
  await open(page);
  await page.locator('.card[data-id="alpha"] .poster').click();
  const d = page.locator("#detail");
  await d.locator('[data-vi="1"]').click();
  await expect(d.locator(".cost2").first()).toHaveText("$23,512without insurance");
  await expect(d.locator(".cost2").nth(1)).toHaveText("No quote yetwith insurance");
  await d.locator(".costtog").click();
  // 8,955.59 + 10,000 + 4,556.50 = 23,512.09: plain rounding would say 8,956 + 10,000 + 4,557 = 23,513
  expect(await amounts(page)).toEqual(["$8,956", "$10,000", "$4,556"]);
  // no Priced miles: 12,000 miles a year since January 1 of the model year, to the nearest 1,000
  const want = await page.evaluate(() => (Math.round((Date.now() - new Date(2015, 0, 1)) / (365.25 * 864e5) * 12) * 1000).toLocaleString("en-US"));
  await expect(d.locator(".facts > div", { has: page.locator("dt", { hasText: /^Est\. miles/ }) }).locator("dd")).toHaveText(want);
});

test("the breakdown compares each part with the middle of your list", async ({ page }) => {
  await open(page);
  await page.locator('.card[data-id="gamma"] .poster').click();
  const d = page.locator("#detail");
  await d.locator(".costtog").click();
  // 4 versions; buy parts 7,831 / 8,956 / 11,188 / 11,747 -> middle 10,072; gamma 11,747 is 1,700 more
  await expect(d.locator(".costparts li").first().locator(".vs")).toHaveText("$1,700 more than the middle of your list");
  await expect(d.locator(".costnote")).toContainText("among the 4 versions");
  // banishing a car changes the middle
  await page.keyboard.press("Escape");
  await page.locator('.card[data-id="beta"] [data-ban]').click();
  await page.locator('.card[data-id="gamma"] .poster').click();
  await expect(page.locator("#detail .costnote")).toContainText("among the 3 versions");
});

test("sorting by 5-year cost, with insurance, and by price", async ({ page }) => {
  await open(page);
  expect(await keys(page, "rest")).toEqual(["beta", "alpha", "gamma"]); // 20,000 / 23,512 / 30,000
  await choose(page, "sort", "costins");
  expect(await keys(page, "rest")).toEqual(["gamma", "beta", "alpha"]); // 35,000 / 40,000 / 51,388
  await choose(page, "sort", "price");
  expect(await keys(page, "rest")).toEqual(["beta", "alpha", "gamma"]); // 7,000 / 8,005 / 10,500
  await choose(page, "sort", "mpg");
  expect((await keys(page, "rest"))[0]).toBe("beta");
  await choose(page, "sort", "name");
  expect(await keys(page, "rest")).toEqual(["alpha", "beta", "gamma"]);
});

test("the price cap goes by each version's price", async ({ page }) => {
  await open(page);
  await choose(page, "max", "9000");
  expect(await keys(page, "rest")).toEqual(["beta", "alpha"]);
  await expect(page.locator("#count")).toContainText("2 of 3 cars");
  // only the 2015 Alpha is under $9,000
  await expect(page.locator('.card[data-id="alpha"] .price')).toHaveText("$8,005");
  await expect(page.locator('.card[data-id="alpha"] .gen')).toHaveText("2015");
  await page.locator("#count [data-clear]").click();
  await expect(page.locator("#count")).toHaveText("3 of 3 cars");
});

test("a Top Pick carries the gold star", async ({ page }) => {
  await open(page);
  await expect(page.locator('.card[data-id="alpha"] .pickstar')).toBeVisible();
  await expect(page.locator('.card[data-id="beta"] .pickstar')).toHaveCount(0);
  // By year: only the year that is one (the 2014 Alpha), on its card and on the car's page
  await page.locator('#view [data-view="year"]').click();
  for (const [year, stars] of [[2014, 1], [2015, 0]]) {
    await expect(page.locator(`.card[data-id="alpha@${year}"] .pickstar`)).toHaveCount(stars);
    await page.locator(`.card[data-id="alpha@${year}"] .poster`).click();
    await expect(page.locator("#detail .pickflag")).toHaveCount(stars);
    await page.keyboard.press("Escape");
  }
});
