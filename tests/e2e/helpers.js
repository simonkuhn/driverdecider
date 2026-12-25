// Shared steps for the browser tests.
const fs = require("fs");
const path = require("path");
const { expect } = require("@playwright/test");

const KEY = "driverdecider.v1";
const FIXTURE = fs.readFileSync(path.join(__dirname, "..", "fixtures", "data.js"), "utf8");

// Any script error on the page fails the test that caused it.
function watchErrors(page) {
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  return errors;
}

// Serve the made-up cars in tests/fixtures/data.js instead of the sheet's. `change` is a line of script that edits
// them first, such as emptying a cell.
async function useFixture(page, change = "") {
  await page.route("**/data.js", (route) => route.fulfill({ contentType: "text/javascript", body: FIXTURE + change }));
  await page.route("**/img/**", (route) => route.fulfill({ status: 404, body: "" }));
}

async function open(page, query = "") {
  await page.goto("./" + query);
  await expect(page.locator("#sections .card").first()).toBeAttached();
}

// The cards on the page, by section (hl = My Picks, rest, gone = Banished), as their keys (id or id@year).
const keys = (page, sect) => page.locator(`.sect.${sect} .card`).evaluateAll((els) => els.map((e) => e.dataset.id));

// On a phone the filters start folded away.
async function showFilters(page) {
  if ((await page.locator("#fold").getAttribute("aria-expanded")) === "false") await page.locator("#fold").click();
}

async function choose(page, id, value) {
  await showFilters(page);
  await page.locator("#" + id).selectOption(value);
}

const saved = (page) => page.evaluate((k) => JSON.parse(localStorage.getItem(k) || "null"), KEY);
const cars = (page) => page.evaluate(() => window.CARS);
// "$7,500–9,000" -> [7500, 9000]
const dollars = (s) => (s.match(/\d[\d,]*/g) || []).map((x) => +x.replace(/,/g, ""));

module.exports = { KEY, watchErrors, useFixture, open, keys, showFilters, choose, saved, cars, dollars };
