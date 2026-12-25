// The page stays where it was scrolled to when the list is built anew. Safari's engine used to move it by up to
// several screens when a car was added or banished, so these tests matter most in the iphone-webkit project.
const { test, expect } = require("@playwright/test");
const { watchErrors, useFixture, open, keys } = require("./helpers");

let errors;
test.beforeEach(async ({ page }) => {
  errors = watchErrors(page);
  // 30 more made-up cars, so the page is several screens long at every size
  await useFixture(page, `;for (let i = 0; i < 30; i++)
    CARS.push({ ...structuredClone(CARS[i % 3]), id: "extra" + i, title: "Extra " + i });`);
});
test.afterEach(() => expect(errors, "script errors on the page").toEqual([]));

// Where the page is scrolled to, once it has been drawn: the engine can still move it until then.
const place = (page) => page.evaluate(() => new Promise((done) =>
  requestAnimationFrame(() => requestAnimationFrame(() => done(Math.round(scrollY))))));

// Puts a button in the middle of the screen and clicks it there. locator.click() can scroll the page by itself first.
async function clickMidway(page, button) {
  await button.evaluate((e) => e.scrollIntoView({ block: "center" }));
  const before = await place(page), { x, y, width, height } = await button.boundingBox();
  await page.mouse.click(x + width / 2, y + height / 2);
  return before;
}

for (const [size, width, height] of [["iPhone 13 mini", 375, 812], ["iPad", 820, 1180], ["desktop", 1440, 900]]) {
  test(`adding, banishing and Undo leave the page where it was, ${size} size`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    await open(page);
    const ids = await keys(page, "rest"), half = Math.floor(ids.length / 2);
    const [added, banished] = [ids[half], ids[half + 1]];
    const button = (id, what) => page.locator(`.sect.rest .card[data-id="${id}"] [data-${what}]`);

    let before = await clickMidway(page, button(added, "hl"));
    expect(before).toBeGreaterThan(height);
    expect(await keys(page, "hl")).toContain(added);
    expect(await place(page)).toBe(before);

    before = await clickMidway(page, button(banished, "ban"));
    expect(await keys(page, "gone")).toEqual([banished]);
    expect(await place(page)).toBe(before);

    await page.locator("#undo").click();
    expect(await keys(page, "rest")).toContain(banished);
    expect(await place(page)).toBe(before);
  });
}

test("the compare table stays where it was moved to sideways", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await open(page, "?h=alpha,beta,gamma,extra0&c=table");
  const side = () => page.locator(".cmpwrap").evaluate((e) => e.scrollLeft);
  await page.locator(".cmpwrap").evaluate((e) => { e.scrollLeft = 90; });
  expect(await side()).toBe(90);
  await page.locator("[data-costcmp]").click();
  await expect(page.locator("[data-costcmp]")).toHaveAttribute("aria-expanded", "true");
  expect(await side()).toBe(90);
  await page.locator("[data-same]").click();
  await expect(page.locator("[data-same]")).toHaveAttribute("aria-pressed", "true");
  expect(await side()).toBe(90);
});
