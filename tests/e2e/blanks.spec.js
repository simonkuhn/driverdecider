// An empty MPG, safety or reliability cell in the sheet shows as a dash, never as a zero or a gap.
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
