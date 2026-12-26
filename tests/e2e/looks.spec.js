// How three things look that Safari's engine used to show differently: the outline on buttons, the photos in the compare
// table and long filter labels.
const { test, expect } = require("@playwright/test");
const { watchErrors, useFixture, open, choose, showFilters } = require("./helpers");

let errors;
test.beforeEach(async ({ page }) => { errors = watchErrors(page); await useFixture(page); });
test.afterEach(() => expect(errors, "script errors on the page").toEqual([]));

// The outline that can be seen around the button that has the focus: "" when there is none.
const outline = (page) => page.evaluate(() => {
  const s = getComputedStyle(document.activeElement);
  return s.outlineStyle === "none" || /, 0\)$|^transparent$/.test(s.outlineColor) ? "" : s.outlineStyle + " " + s.outlineWidth;
});

test("a tap or a click leaves no outline behind, a key shows it", async ({ page }) => {
  await open(page, "?h=alpha,beta");
  await page.locator('.sect.hl [data-tog="hl"]').click(); // drawn anew, and given the focus back
  await expect(page.locator('.sect.hl [data-tog="hl"]')).toBeFocused();
  expect(await outline(page)).toBe("");
  await page.locator('.sect.hl [data-tog="hl"]').click();
  await page.locator(".sect.rest .card [data-open]").first().click(); // puts the focus on the X
  await expect(page.locator("#dClose")).toBeFocused();
  expect(await outline(page)).toBe("");
  await page.keyboard.press("Tab");
  expect(await outline(page)).toBe("solid 2px");
  await page.keyboard.press("Escape");
  await expect(page.locator("#detail")).toBeHidden();
  await page.locator('.sect.hl [data-tog="hl"]').focus();
  await page.keyboard.press("Enter");
  await expect(page.locator('.sect.hl [data-tog="hl"]')).toBeFocused();
  expect(await outline(page)).toBe("solid 2px");
});

test("the photos in the compare table stay small, whatever the size of the file", async ({ page }) => {
  await page.route("**/img/**", (route) => route.fulfill({ contentType: "image/svg+xml", body: '<svg xmlns="http://www.w3.org/2000/svg" width="680" height="425"/>' }));
  for (const [width, height] of [[812, 375], [820, 1180], [1440, 900]]) {
    await page.setViewportSize({ width, height });
    await open(page, "?h=alpha,beta&c=table");
    const photos = page.locator(".cmp img");
    await expect(photos).toHaveCount(2);
    for (const photo of await photos.all()) {
      await expect.poll(() => photo.evaluate((e) => e.naturalWidth)).toBe(680);
      expect(await photo.evaluate((e) => Math.round(e.getBoundingClientRect().width)), `at ${width} wide`).toBeLessThanOrEqual(180);
    }
  }
});

// A label that is too long is cut off, in Safari 26 even without a "…": "Reliability: Medium or High" read "Reliability:
// Medium". So the long choices get the room they need (measured as the dropdown's width, because the fonts can differ).
const wide = (page, id) => page.locator("#" + id).evaluate((e) => Math.round(e.getBoundingClientRect().width));

test("a long Safety or Reliability choice gets a row of its own on a phone", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await open(page);
  await showFilters(page);
  expect(await wide(page, "safe")).toBeLessThan(180);
  expect(await wide(page, "rel")).toBeLessThan(180);
  await choose(page, "rel", "High");
  expect(await wide(page, "rel")).toBeGreaterThan(320);
  await choose(page, "rel", "Med");
  await choose(page, "safe", "Med");
  expect(await wide(page, "rel")).toBeGreaterThan(320);
  expect(await wide(page, "safe")).toBeGreaterThan(320);
  await choose(page, "rel", "");
  await choose(page, "safe", "");
  expect(await wide(page, "rel")).toBeLessThan(180);
});

for (const [size, width, height] of [["iPhone 13 mini sideways", 812, 375], ["iPad", 820, 1180]]) {
  test(`the longest sort label gets two columns, ${size} size`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    await open(page);
    await showFilters(page);
    const bar = () => page.locator(".row2").evaluate((e) => Math.round(e.getBoundingClientRect().height)), before = await bar();
    expect(await wide(page, "sort")).toBeLessThan(270);
    await choose(page, "sort", "costins");
    expect(await wide(page, "sort")).toBeGreaterThan(480);
    expect(await bar()).toBe(before); // no taller: the price moves up into the gap
  });
}
