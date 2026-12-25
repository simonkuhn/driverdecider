// My Picks and Banished, kept in this browser's local storage.
const { test, expect } = require("@playwright/test");
const { watchErrors, useFixture, open, keys, choose, saved, cars } = require("./helpers");

const DEF_HL = ["impreza4", "impreza5", "corolla10", "corolla11"];
let errors;
test.beforeEach(({ page }) => { errors = watchErrors(page); });
test.afterEach(() => expect(errors, "script errors on the page").toEqual([]));

test("a first visit starts with the default picks, and nothing is saved until a change", async ({ page }) => {
  await open(page);
  const ids = (await cars(page)).map((c) => c.id);
  expect((await keys(page, "hl")).sort()).toEqual(DEF_HL.filter((x) => ids.includes(x)).sort());
  expect(await saved(page)).toBeNull();
});

test("a first visit says how many cars My Picks starts with", async ({ page }) => {
  // two of the four starting picks are gone from the sheet
  await useFixture(page, ';CARS[0].id = "impreza4"; CARS[1].id = "corolla11";');
  await open(page);
  await expect(page.locator(".sect.hl .hint")).toContainText("My Picks starts with two cars.");
  await page.locator('#view [data-view="year"]').click(); // three year cards, still two cars
  await expect(page.locator(".sect.hl .hint")).toContainText("My Picks starts with two cars.");
});

test("the menu names the list as its heading does when the filters hide every pick", async ({ page }) => {
  await useFixture(page);
  await open(page);
  await page.locator('.card[data-id="gamma"] [data-hl]').click(); // $10,500
  await page.locator('.card[data-id="alpha"] [data-ban]').click();
  await choose(page, "max", "9000");
  await expect(page.locator(".sect.rest h2")).toHaveText("The rest");
  await expect(page.locator('#jump [data-jump="rest"] span').first()).toHaveText("The rest");
});

test("adding a car to My Picks is kept after a reload, and Undo takes it back", async ({ page }) => {
  await open(page);
  const [id, id2] = await keys(page, "rest");
  await page.locator(`.sect.rest .card[data-id="${id}"] [data-hl]`).click();
  expect(await keys(page, "hl")).toContain(id);
  expect(await keys(page, "rest")).not.toContain(id);
  await expect(page.locator("#toast")).toContainText("added to My Picks");
  expect((await saved(page)).hl).toContain(id);
  await page.reload();
  expect(await keys(page, "hl")).toContain(id);

  await page.locator(`.sect.rest .card[data-id="${id2}"] [data-hl]`).click();
  expect(await keys(page, "hl")).toContain(id2);
  await page.locator("#undo").click();
  expect(await keys(page, "hl")).not.toContain(id2);
  expect(await keys(page, "rest")).toContain(id2);
  expect((await saved(page)).hl).not.toContain(id2);

  // taking it out again
  await page.locator(`.sect.hl .card[data-id="${id}"] [data-hl]`).click();
  expect(await keys(page, "rest")).toContain(id);
  expect((await saved(page)).hl).not.toContain(id);
});

test("a banished car moves to Banished and can be brought back", async ({ page }) => {
  await open(page);
  const [id] = await keys(page, "rest");
  await page.locator(`.sect.rest .card[data-id="${id}"] [data-ban]`).click();
  await expect(page.locator("#toast")).toContainText("banished");
  expect(await keys(page, "rest")).not.toContain(id);
  expect(await keys(page, "gone")).toEqual([id]);
  expect((await saved(page)).ban).toEqual([id]);
  await page.reload();
  expect(await keys(page, "gone")).toEqual([id]);
  await page.locator(".sect.gone [data-tog]").click();
  await page.locator(`.sect.gone .card[data-id="${id}"] [data-back]`).click();
  expect(await keys(page, "rest")).toContain(id);
  expect((await saved(page)).ban).toEqual([]);
});

test("banishing a pick takes it out of My Picks", async ({ page }) => {
  await open(page);
  const [id] = await keys(page, "rest");
  await page.locator(`.sect.rest .card[data-id="${id}"] [data-hl]`).click();
  await page.locator(`.sect.hl .card[data-id="${id}"] [data-ban]`).click();
  expect(await keys(page, "hl")).not.toContain(id);
  expect((await saved(page)).hl).not.toContain(id);
  expect((await saved(page)).ban).toEqual([id]);
});

test("a year picked or banished on its own gets its own card in By model", async ({ page }) => {
  await open(page);
  const c = (await cars(page)).find((x) => !DEF_HL.includes(x.id) && new Set(x.rows.map((r) => r.Year)).size >= 3);
  test.skip(!c, "no car with three model years outside the default picks");
  const years = [...new Set(c.rows.map((r) => r.Year))].sort();
  await page.locator('#view [data-view="year"]').click();
  await page.locator(`.sect.rest .card[data-id="${c.id}@${years[0]}"] [data-hl]`).click();
  await page.locator(`.sect.rest .card[data-id="${c.id}@${years[1]}"] [data-ban]`).click();
  await page.locator('#view [data-view="model"]').click();
  expect(await keys(page, "hl")).toContain(`${c.id}@${years[0]}`);
  expect(await keys(page, "gone")).toContain(`${c.id}@${years[1]}`);
  // the model's own card keeps the other years
  expect(await keys(page, "rest")).toContain(c.id);
  const label = await page.locator(`.sect.rest .card[data-id="${c.id}"] .gen`).textContent();
  expect(label).not.toContain(String(years[0]));
  expect(label).not.toContain(String(years[1]));
  // the year card's details act on that year
  await page.locator(`.sect.hl .card[data-id="${c.id}@${years[0]}"] .poster`).click();
  await expect(page.locator("#detail .dacts [data-ban]")).toHaveText(new RegExp(`Banish ${years[0]}`));
});

test("My Picks can be compared in a table", async ({ page }) => {
  await open(page);
  const [a, b] = await keys(page, "rest");
  await page.locator(`.sect.rest .card[data-id="${a}"] [data-hl]`).click();
  await page.locator(`.sect.rest .card[data-id="${b}"] [data-hl]`).click();
  const n = (await keys(page, "hl")).length;
  await page.locator('[data-cmp="table"]').click();
  await expect(page.locator("table.cmp thead th")).toHaveCount(n + 1);
  await expect(page.locator("table.cmp tbody th", { hasText: "5-year cost" }).first()).toBeAttached();
  await page.locator(`table.cmp .rm[data-hl="${a}"]`).click();
  await expect(page.locator("table.cmp thead th")).toHaveCount(n);
});

// ---- the site open in two tabs ----
async function secondTab(page, before = () => {}) {
  const p = await page.context().newPage();
  p.on("pageerror", (e) => errors.push(e.message));
  await before(p);
  await open(p);
  return p;
}

test("two open tabs keep each other's picks and banished cars", async ({ page }) => {
  await open(page);
  const other = await secondTab(page);
  const [a, b, c] = await keys(page, "rest");
  await page.locator(`.sect.rest .card[data-id="${a}"] [data-hl]`).click();
  await page.locator(`.sect.rest .card[data-id="${b}"] [data-ban]`).click();
  await expect(page.locator("#toast")).toBeVisible();
  // the other tab shows both without a reload, and its own change is saved with them
  await expect.poll(() => keys(other, "hl")).toContain(a);
  await expect.poll(() => keys(other, "rest")).not.toContain(b);
  await other.locator(`.sect.rest .card[data-id="${c}"] [data-hl]`).click();
  const now = await saved(other);
  expect(now.hl).toEqual(expect.arrayContaining([a, c]));
  expect(now.ban).toEqual([b]);
  // the Undo left on the first tab's screen would have taken back the second tab's change as well
  await expect.poll(() => keys(page, "hl")).toContain(c);
  await expect(page.locator("#toast")).toBeHidden();
});

test("a tab that was asleep takes over the other tab's picks when it is back in front", async ({ page }) => {
  await open(page);
  // a tab that sleeps is not told of the change
  const other = await secondTab(page, (p) => p.addInitScript(() => addEventListener("storage", (e) => e.stopImmediatePropagation())));
  const [a, b] = await keys(page, "rest");
  await page.locator(`.sect.rest .card[data-id="${a}"] [data-hl]`).click();
  expect((await saved(other)).hl).toContain(a);
  expect(await keys(other, "hl")).not.toContain(a);
  await other.evaluate(() => document.dispatchEvent(new Event("visibilitychange")));
  expect(await keys(other, "hl")).toContain(a);
  await other.locator(`.sect.rest .card[data-id="${b}"] [data-hl]`).click();
  expect((await saved(page)).hl).toEqual(expect.arrayContaining([a, b]));
});
