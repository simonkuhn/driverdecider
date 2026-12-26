// An empty cell in the sheet: MPG, safety and reliability show a dash, never a zero or a gap; a summary is taken from the
// car's other years; and without a CarGurus id there is no CarGurus link.
const { test, expect } = require("@playwright/test");
const { watchErrors, useFixture, open, keys, choose } = require("./helpers");

let errors;
test.beforeEach(({ page }) => { errors = watchErrors(page); });
test.afterEach(() => expect(errors, "script errors on the page").toEqual([]));

const stat = (page, id, name) => page.locator(`.card[data-id="${id}"] .billing .st`, { has: page.locator("small", { hasText: name }) }).locator("b");
const mpgFact = (page) => page.locator("#detail .facts > div", { has: page.locator("dt", { hasText: /^MPG$/ }) }).locator("dd");
// the fixture's cars by position: 0 alpha (2014, 2015), 1 beta, 2 gamma
const empty = (car, row, ...cells) => `;for (const k of ${JSON.stringify(cells)}) CARS[${car}].rows[${row}][k] = null;`;

test("a car with no MPG shows a dash and sorts last by MPG", async ({ page }) => {
  await useFixture(page, empty(1, 0, "Combined MPG", "Annual fuel $"));
  await open(page);
  await expect(stat(page, "beta", "MPG")).toHaveText("—");
  await expect(stat(page, "gamma", "MPG")).toHaveText("30");
  await choose(page, "sort", "mpg");
  expect((await keys(page, "rest")).at(-1)).toBe("beta");
  await page.locator('.card[data-id="beta"] .poster').click();
  await expect(mpgFact(page)).toHaveText("—");
});

test("a card's MPG goes by the years that have one", async ({ page }) => {
  await useFixture(page, empty(0, 0, "Combined MPG"));
  await open(page);
  await expect(stat(page, "alpha", "MPG")).toHaveText("30");
  await page.locator('.card[data-id="alpha"] .poster').click();
  await page.locator('#detail [data-vi="0"]').click();
  await expect(mpgFact(page)).toHaveText("$2,000 a year");
  await page.locator('#detail [data-vi="1"]').click();
  await expect(mpgFact(page)).toHaveText("30 combined · $2,000 a year");
});

test("an empty safety or reliability level shows a dash on the card", async ({ page }) => {
  await useFixture(page, empty(2, 0, "Safety level (High/Med/Low)", "Reliability (High/Med/Low)"));
  await open(page);
  await expect(stat(page, "gamma", "Safety")).toHaveText("—");
  await expect(stat(page, "gamma", "Reliability")).toHaveText("—");
  await expect(stat(page, "beta", "Safety")).toHaveText("High");
});

test("a summary missing on the first year is taken from another", async ({ page }) => {
  await useFixture(page, empty(0, 0, "Summary"));
  await open(page);
  await expect(page.locator('.card[data-id="alpha"] .tag')).toHaveText("A made-up car for testing.");
  await page.locator('.card[data-id="alpha"] .poster').click();
  await expect(page.locator("#detail .sum")).toHaveText("A made-up car for testing.");
});

test("a car without a CarGurus id has no CarGurus links", async ({ page }) => {
  const links = page.locator('#detail a[href*="cargurus.com"]');
  await useFixture(page, ';CARS[1].cg = "d1";');
  await open(page);
  await page.locator('.card[data-id="alpha"] .poster').click();
  await expect(page.locator("#detail dt", { hasText: "Number for sale" })).toBeAttached();
  await expect(links).toHaveCount(0);
  await page.keyboard.press("Escape");
  await page.locator('.card[data-id="beta"] .poster').click();
  await expect(links).toHaveCount(2); // the number for sale and the button; the line for all years needs more than one
});
