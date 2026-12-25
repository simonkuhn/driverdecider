// Which version a car opens on, checked on the made-up cars in tests/fixtures/data.js: always one its card shows.
const { test, expect } = require("@playwright/test");
const { watchErrors, useFixture, open, choose } = require("./helpers");

let errors;
test.beforeEach(async ({ page }) => { errors = watchErrors(page); await useFixture(page); await open(page); });
test.afterEach(() => expect(errors, "script errors on the page").toEqual([]));

// alpha is a 2014 at $10,000 and a 2015 at $8,005
const card = (page, key = "alpha") => page.locator(`.card[data-id="${key}"]`);
const view = (page, v) => page.locator(`#view [data-view="${v}"]`).click();
async function opensOn(page, version, key) {
  await card(page, key).locator(".poster").click({ position: { x: 20, y: 20 } }); // a banished card has a button in the middle
  await expect(page.locator('#detail [data-vi][aria-pressed="true"] b')).toHaveText(version);
  await page.keyboard.press("Escape");
}

test("a card opens on the version read last, unless the filters hide it", async ({ page }) => {
  await opensOn(page, "2014");
  await choose(page, "max", "9000");
  await expect(card(page).locator(".gen")).toHaveText("2015");
  await opensOn(page, "2015");
  await page.locator("#count [data-clear]").click();
  await opensOn(page, "2015");
});

test("a card does not open on a year that was banished on its own", async ({ page }) => {
  await view(page, "year");
  await card(page, "alpha@2014").locator("[data-ban]").click();
  await view(page, "model");
  await expect(card(page).locator(".gen")).toHaveText("2015");
  await opensOn(page, "2015");
  // the banished year still opens from its own card
  await page.locator(".sect.gone [data-tog]").click();
  await opensOn(page, "2014", "alpha@2014");
  await opensOn(page, "2015");
});

test("a card does not open on a year that has its own card in My Picks", async ({ page }) => {
  await view(page, "year");
  await card(page, "alpha@2014").locator("[data-hl]").click();
  await view(page, "model");
  await opensOn(page, "2015");
  await opensOn(page, "2014", "alpha@2014");
});

test("a banished car opens on the version read last", async ({ page }) => {
  await card(page).locator(".poster").click();
  await page.locator('#detail [data-vi="1"]').click();
  await page.keyboard.press("Escape");
  await card(page).locator("[data-ban]").click();
  await page.locator(".sect.gone [data-tog]").click();
  await opensOn(page, "2015");
});
