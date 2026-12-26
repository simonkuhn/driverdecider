// Temporary, for this branch only: opens the site in Safari itself, on a simulated iPhone or iPad or on the Mac, through
// Apple's safaridriver, and prints what it measures. Pictures go to shots/. Usage: node check.js iphone|ipad|mac
const { execFileSync, spawn } = require("child_process");
const fs = require("fs");
const kind = process.argv[2], OLD = "http://127.0.0.1:4180/", NEW = "http://127.0.0.1:4181/", DRIVER = "http://127.0.0.1:4444";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const log = (k, v) => console.log(`@@ ${k}: ${typeof v === "string" ? v : JSON.stringify(v)}`);
const run = (...a) => { try { return execFileSync(a[0], a.slice(1), { encoding: "utf8", timeout: 300000, stdio: ["ignore", "pipe", "pipe"] }).trim(); } catch (e) { throw new Error(`${a.join(" ")}: ${(e.stderr || e.message || "").toString().trim().slice(0, 500)}`); } };
fs.mkdirSync("shots", { recursive: true });

async function wd(method, path, body, ms = 60000) {
  const r = await fetch(DRIVER + path, { method, headers: { "content-type": "application/json" }, body: body ? JSON.stringify(body) : undefined, signal: AbortSignal.timeout(ms) });
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(`${method} ${path}: ${r.status} ${JSON.stringify(j.value || j).slice(0, 400)}`);
  return j.value;
}
let S = "", udid = "";
const EL = "element-6066-11e4-a52e-4f735466cecf";
const go = (u) => wd("POST", `/session/${S}/url`, { url: u });
const js = (script, ...args) => wd("POST", `/session/${S}/execute/sync`, { script, args });
const jsa = (script, ...args) => wd("POST", `/session/${S}/execute/async`, { script: `const cb = arguments[arguments.length - 1]; ${script}`, args });
const find = async (css) => (await wd("POST", `/session/${S}/element`, { using: "css selector", value: css }))[EL];
const click = async (css) => wd("POST", `/session/${S}/element/${await find(css)}/click`, {});
const pointer = kind === "mac" ? "mouse" : "touch";
const tapAt = (x, y) => wd("POST", `/session/${S}/actions`, { actions: [{ type: "pointer", id: "p1", parameters: { pointerType: pointer }, actions: [
  { type: "pointerMove", duration: 0, x: Math.round(x), y: Math.round(y), origin: "viewport" }, { type: "pointerDown", button: 0 }, { type: "pause", duration: 80 }, { type: "pointerUp", button: 0 }] }] });
const drag = (x, y0, y1, ms = 350) => wd("POST", `/session/${S}/actions`, { actions: [{ type: "pointer", id: "p1", parameters: { pointerType: pointer }, actions: [
  { type: "pointerMove", duration: 0, x, y: y0, origin: "viewport" }, { type: "pointerDown", button: 0 }, { type: "pointerMove", duration: ms, x, y: y1, origin: "viewport" }, { type: "pointerUp", button: 0 }] }] });
const shot = async (name) => fs.writeFileSync(`shots/${name}.png`, Buffer.from(await wd("GET", `/session/${S}/screenshot`), "base64"));
const device = (name) => udid ? run("xcrun", "simctl", "io", udid, "screenshot", `shots/${name}.png`) : run("screencapture", "-x", `shots/${name}.png`);
async function step(name, fn) {
  const t = Date.now(); let ok = "done";
  try { await fn(); } catch (e) { ok = "FAILED " + String(e.message || e).slice(0, 700); try { await shot("failed-" + name.replace(/\W+/g, "-")); } catch {} }
  log(`step ${name}`, `${ok} (${((Date.now() - t) / 1000).toFixed(1)} s)`);
}
const ready = () => jsa(`const t = setInterval(() => { if (!document.querySelector('#sections .card')) return; clearInterval(t);
  document.fonts.ready.then(() => Promise.race([Promise.all([...document.images].map((i) => i.complete ? 0 : new Promise((r) => { i.onload = i.onerror = r; }))), new Promise((r) => setTimeout(r, 8000))])).then(() => cb(1)); }, 50);`);
const fresh = async (base, q = "") => { await go(base); await ready(); await js("localStorage.clear()"); await go(base + (q || "?")); await ready(); };
const place = () => js("return { y: Math.round(scrollY), h: document.documentElement.scrollHeight }");
const center = (css) => js("document.querySelector(arguments[0]).scrollIntoView({ block: 'center' })", css);

async function start() {
  if (kind !== "mac") {
    const list = (w) => JSON.parse(run("xcrun", "simctl", "list", w, "-j"))[w];
    const runtimes = list("runtimes").filter((r) => r.isAvailable && /^iOS/.test(r.name)); log("iOS versions here", runtimes.map((r) => `${r.name} ${r.buildversion}`).join(", "));
    const num = (v) => v.split(".").reduce((a, x, i) => a + +x / 1000 ** i, 0), types = list("devicetypes");
    runtimes.sort((a, b) => num(b.version) - num(a.version)); // newest first; one of them can be for a single new iPhone only
    find: for (const name of kind === "iphone" ? ["iPhone 13 mini", "iPhone 12 mini", "iPhone 17e", "iPhone 16e", "iPhone 17"] : ["iPad (A16)", "iPad (10th generation)", "iPad Air 11-inch (M3)", "iPad Air 11-inch (M2)", "iPad Air (5th generation)"]) {
      const t = types.find((x) => x.name === name); if (!t) { log("no such device", name); continue; }
      for (const rt of runtimes) try { udid = run("xcrun", "simctl", "create", "check-" + kind, t.identifier, rt.identifier); log("device", `${name}, ${rt.name} ${rt.buildversion}`); break find; } catch (e) { log("cannot make", `${name} with ${rt.identifier}`); }
    }
    run("xcrun", "simctl", "boot", udid); run("xcrun", "simctl", "bootstatus", udid, "-b"); run("xcrun", "simctl", "ui", udid, "appearance", "dark"); log("booted", udid);
    try { run("open", "-a", "Simulator", "--args", "-CurrentDeviceUDID", udid); } catch (e) { log("Simulator app", e.message); }
  }
  const d = spawn("safaridriver", ["-p", "4444"], { stdio: "inherit" }); process.on("exit", () => d.kill());
  for (let i = 0; i < 40; i++) { try { await wd("GET", "/status", undefined, 2000); break; } catch { await sleep(500); } }
  const caps = kind === "mac" ? { browserName: "safari" } : { browserName: "safari", platformName: "iOS", "safari:useSimulator": true, "safari:deviceUDID": udid };
  for (let i = 1; ; i++) { try { const v = await wd("POST", "/session", { capabilities: { alwaysMatch: caps } }, 240000); S = v.sessionId; log("session", v.capabilities); break; } catch (e) { log(`no session, try ${i}`, e.message); if (i === 3) throw e; await sleep(5000); } }
  await wd("POST", `/session/${S}/timeouts`, { script: 30000, pageLoad: 60000, implicit: 0 });
}
const size = async (w, h) => { // Mac only: the inside of the window
  await wd("POST", `/session/${S}/window/rect`, { x: 0, y: 30, width: w, height: h + 90 });
  const d = await js("return [innerWidth, innerHeight]"); await wd("POST", `/session/${S}/window/rect`, { x: 0, y: 30, width: w + (w - d[0]), height: h + 90 + (h - d[1]) });
  log("window", await js("return [innerWidth, innerHeight]"));
};

async function jumps(which, base, view) {
  await fresh(base); if (view === "year") { await js("document.querySelector('#view [data-view=year]').click()"); await sleep(500); }
  const id = (k) => js("const c = [...document.querySelectorAll('.sect.rest .card')]; return c[Math.floor(c.length / 2) + arguments[0]].dataset.id", k);
  for (const [what, attr] of [["add", "hl"], ["banish", "ban"]]) {
    const b = `.sect.rest .card[data-id="${await id(0)}"] [data-${attr}]`; await center(b); await sleep(700);
    const a = await place(); await click(b); await sleep(900); const z = await place();
    log(`moves, ${which} page, by ${view}, ${what}`, `${z.y - a.y} px (from ${a.y}, page ${a.h} -> ${z.h})`);
  }
  const a = await place(); await click("#undo"); await sleep(900); const z = await place(); log(`moves, ${which} page, by ${view}, Undo`, `${z.y - a.y} px (from ${a.y})`);
}

async function checks(tag) {
  await step(`${tag} environment`, async () => {
    await fresh(NEW);
    log("environment", await js(`const p = document.createElement('div'); p.style.cssText = 'position:fixed;visibility:hidden;padding:env(safe-area-inset-top) env(safe-area-inset-right) env(safe-area-inset-bottom) env(safe-area-inset-left)'; document.body.append(p); const s = getComputedStyle(p).padding; p.remove();
      return { ua: navigator.userAgent, inside: [innerWidth, innerHeight], screen: [screen.width, screen.height], dpr: devicePixelRatio, safeArea: s, dark: matchMedia('(prefers-color-scheme: dark)').matches, scrollAnchoring: CSS.supports('overflow-anchor', 'none'), wide: document.documentElement.scrollWidth, scale: visualViewport.scale }`));
    await shot(`${tag}-top`); device(`${tag}-device-top`);
  });
  for (const view of ["model", "year"]) for (const [which, base] of [["old", OLD], ["new", NEW]]) await step(`${tag} jumps ${which} ${view}`, () => jumps(which, base, view));
  await step(`${tag} toast and Sections button`, async () => { await fresh(NEW); await js("scrollTo(0, 1500)"); await sleep(600); await js("document.querySelector('.sect.rest .card [data-ban]').click()"); await sleep(900); device(`${tag}-device-toast`); });
  await step(`${tag} open a car`, async () => {
    await fresh(NEW); await center('.sect.rest .card [data-open]'); await sleep(500); const a = await place();
    await click(".sect.rest .card [data-open]"); await sleep(1200);
    log(`${tag} X button`, await js(`const a = document.activeElement, c = document.getElementById('dClose'), s = getComputedStyle(c); return { focusOn: a.id || a.className || a.tagName, focusVisible: c.matches(':focus-visible'), outline: s.outlineStyle + ' ' + s.outlineWidth + ' ' + s.outlineColor, car: document.querySelector('dialog').open }`));
    await shot(`${tag}-car`); device(`${tag}-device-car`);
    await click("#dClose"); await sleep(900); const z = await place(); log(`${tag} closing a car`, `page moved ${z.y - a.y} px, focus on ${await js("const a = document.activeElement; return a.className || a.tagName")}`);
  });
  await step(`${tag} compare`, async () => {
    for (const picks of ["corolla11,impreza4", "corolla11,impreza4,golf"]) {
      await fresh(NEW, `?h=${picks}&c=table`); await center(".cmpwrap"); await sleep(400);
      log(`${tag} compare ${picks.split(",").length} picks`, await js(`const t = document.querySelector('.cmp'), i = t.querySelector('img').getBoundingClientRect(), w = document.querySelector('.cmpwrap').getBoundingClientRect(); return { table: Math.round(t.getBoundingClientRect().width), frame: Math.round(w.width), photo: [Math.round(i.width), Math.round(i.height)] }`));
      await js("scrollTo(0, document.querySelector('.cmpwrap').getBoundingClientRect().top + scrollY - 200)"); await sleep(300); await shot(`${tag}-compare-${picks.split(",").length}`);
    }
  });
  await step(`${tag} labels`, async () => {
    await fresh(NEW); await js("if (document.querySelector('#fold').getAttribute('aria-expanded') === 'false') document.querySelector('#fold').click()");
    await js("for (const [i, v] of [['safe', 'Med'], ['rel', 'Med'], ['sort', 'costins']]) { const e = document.getElementById(i); e.value = v; e.dispatchEvent(new Event('change', { bubbles: true })); }"); await sleep(400);
    await js("document.querySelector('.filters').scrollIntoView({ block: 'start' })"); await sleep(300); await shot(`${tag}-labels`);
    log(`${tag} label boxes`, await js("return [...document.querySelectorAll('.filters select')].map((e) => { const r = e.getBoundingClientRect(); return [e.id, Math.round(r.width), getComputedStyle(e).fontSize, e.selectedOptions[0].text]; })"));
  });
  await step(`${tag} tap a dropdown`, async () => {
    await fresh(NEW); await js("if (document.querySelector('#fold').getAttribute('aria-expanded') === 'false') document.querySelector('#fold').click()"); await sleep(300); await center("#safe"); await sleep(400);
    const v = () => js("return { scale: +visualViewport.scale.toFixed(3), width: Math.round(visualViewport.width), left: Math.round(visualViewport.offsetLeft), y: Math.round(scrollY), focus: document.activeElement.id }");
    const r = await js("const r = document.getElementById('safe').getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]"); log(`${tag} before the dropdown`, await v());
    await tapAt(r[0], r[1]); await sleep(1500); device(`${tag}-device-dropdown`); log(`${tag} dropdown open`, await v());
    await tapAt(20, 300); await sleep(1200); log(`${tag} dropdown closed`, await v()); device(`${tag}-device-dropdown-closed`);
  });
  await step(`${tag} reload, and Back from another page`, async () => {
    await fresh(NEW); await js("scrollTo(0, 2400)"); await sleep(1500); const a = await place(); await wd("POST", `/session/${S}/refresh`, {}); await ready(); await sleep(800); log(`${tag} reload`, `${(await place()).y - a.y} px (from ${a.y})`);
    await js("scrollTo(0, 2400)"); await sleep(1500); const b = await place(); await go(NEW + "robots.txt"); await sleep(800); await wd("POST", `/session/${S}/back`, {}); await sleep(1200); await ready(); log(`${tag} Back from another page`, `${(await place()).y - b.y} px (from ${b.y})`);
  });
}

(async () => {
  await start();
  if (kind === "mac") for (const [w, h] of [[1440, 900], [1080, 800]]) { await step(`mac window ${w}`, () => size(w, h)); await checks("mac" + w); }
  else {
    await checks(kind);
    await step("drag to scroll", async () => { await fresh(NEW); const a = await place(); await drag(180, 560, 260); await sleep(1500); log("dragged up 300 px", `page moved ${(await place()).y - a.y} px`); device(`${kind}-device-scrolled`); });
    await step("turn sideways", async () => {
      for (const how of [["osascript", "-e", 'tell application "Simulator" to activate', "-e", "delay 1", "-e", 'tell application "System Events" to key code 123 using command down']]) { run(...how); await sleep(3000); }
      const d = await js("return [innerWidth, innerHeight]"); log("sideways", d); device(`${kind}-device-sideways`); if (d[0] < d[1]) throw new Error("still upright");
      await checks(kind + "-land");
    });
  }
  await wd("DELETE", `/session/${S}`).catch(() => {});
  process.exit(0);
})().catch((e) => { log("stopped", String(e.stack || e)); process.exit(1); });
