// Prints every outside link the site's car pages show, one JSON object per line: {url, site, car, year}.
// The link code is read from web/page.html itself (the "links out" block), so this can't drift from the page.
//   node tools/site_links.js [data.js]     (site/data.js unless another file is given)
const fs = require("fs");
const path = require("path");
const root = path.join(__dirname, "..");
const page = fs.readFileSync(path.join(root, "web/page.html"), "utf8");
const start = page.indexOf("// ---- links out ----");
const end = page.indexOf("const a = (", start);
if (start < 0 || end < 0) throw new Error("web/page.html: the links out block was not found");
const data = fs.readFileSync(process.argv[2] || path.join(root, "site/data.js"), "utf8");
const window = {};
new Function("window", data)(window);
const L = new Function(page.slice(start, end) + "\nreturn L;")();
const seen = new Set();
const out = (url, site, c, y) => {
  if (!url || seen.has(url)) return;
  seen.add(url);
  console.log(JSON.stringify({ url, site, car: `${y ? y + " " : ""}${c.brand} ${c.title}`, card: c.id, make: c.make, nhtsa: site === "nhtsa" ? decodeURIComponent(decodeURIComponent(url.split("/").pop())) : undefined, year: y }));
};
for (const c of window.CARS) {
  const years = c.rows.map((r) => r.Year);
  out(L.repairpal(c), "repairpal", c);
  if (c.cg) out(L.cargurus(c, Math.min(...years), Math.max(...years)), "cargurus", c);
  for (const r of c.rows) {
    const y = r.Year;
    out(L.kbb(c, y), "kbb", c, y);
    out(L.nhtsa(c, y), "nhtsa", c, y);
    out(L.iihs(c, y, r), "iihs", c, y);
    out(L.cr(c, y), "cr", c, y);
    if (c.cg) out(L.cargurus(c, y), "cargurus", c, y);
    const k = L.carsurvey(c, y);
    if (k) out(k.href, "carsurvey", c, y);
  }
}
