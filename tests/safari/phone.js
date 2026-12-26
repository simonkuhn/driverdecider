// Temporary, for this branch only: opens the site in Safari on a simulated iPhone or iPad and prints what it measures.
// The page is driven from inside: a small script added to it asks this program what to run and sends the answer back.
// Pictures of the whole screen go to shots/. Usage: node phone.js iphone|ipad
const { execFile, execFileSync, spawn } = require("child_process");
const fs = require("fs"), http = require("http");
const kind = process.argv[2], taps = process.argv[3] === "taps"; // taps: only the parts that need real touches
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const log = (k, v) => console.log(`@@ ${k}: ${typeof v === "string" ? v : JSON.stringify(v)}`);
const run = (...a) => { try { return execFileSync(a[0], a.slice(1), { encoding: "utf8", timeout: 240000, stdio: ["ignore", "pipe", "pipe"] }).trim(); } catch (e) { throw new Error(`${a.join(" ")}: ${((e.stderr || "") + (e.stdout || "") || e.message).toString().trim().slice(0, 500)}`); } };
fs.mkdirSync("shots", { recursive: true });

// ---- the way in: each port passes the site on from another one, with the script added ----
const DRIVE = `(() => { const id = Math.random().toString(36).slice(2);
  const at = encodeURIComponent((performance.getEntriesByType("navigation")[0] || {}).name || location.href);
  const ask = async (last) => { for (;;) { try { const r = await fetch("/__next?id=" + id + "&u=" + at, { method: "POST", body: JSON.stringify(last || {}) }); last = null; const j = await r.json(); if (!j.script) continue;
    try { last = { n: j.n, value: await (new Function("args", "return (async () => { " + j.script + " })()"))(j.args) }; } catch (e) { last = { n: j.n, error: String(e && e.stack || e) }; } } catch (e) { await new Promise((r) => setTimeout(r, 300)); } } };
  ask(); })();`;
let page = null, waiting = null, n = 0, jobs = new Map(), queue = null; // page: the id of the page that is open now
const seen = new Set(); let onNew = null, want = null; // want: the address the check is waiting for; other pages that open are left alone
process.on("unhandledRejection", (e) => log("not waited for", String(e.message || e).slice(0, 200)));
function serve(port, from) {
  http.createServer((q, s) => {
    if (q.url === "/__drive.js") { s.setHeader("content-type", "text/javascript"); s.end(DRIVE); return; }
    if (q.url.startsWith("/__next")) {
      const { id, u } = Object.fromEntries(new URL(q.url, "http://x").searchParams); let body = ""; q.on("data", (d) => body += d); q.on("end", () => {
        if (!seen.has(id)) { seen.add(id); if (want && u !== want) log("another page opened", u); else { page = id; onNew?.(); onNew = null; } }
        try { const m = JSON.parse(body || "{}"); if (m.n && jobs.has(m.n)) { const j = jobs.get(m.n); jobs.delete(m.n); m.error ? j.no(new Error(m.error)) : j.yes(m.value); } } catch {}
        const t = setTimeout(() => { if (waiting?.s === s) waiting = null; s.end("{}"); }, 8000);
        if (id !== page) { clearTimeout(t); s.end("{}"); return; }
        waiting = { s, t }; pump(); }); return;
    }
    const r = http.request({ host: "127.0.0.1", port: from, path: q.url, method: q.method, headers: { ...q.headers, host: `127.0.0.1:${from}` } }, (a) => {
      if (!/text\/html/.test(a.headers["content-type"] || "")) { s.writeHead(a.statusCode, a.headers); a.pipe(s); return; }
      const parts = []; a.on("data", (d) => parts.push(d)); a.on("end", () => { const h = { ...a.headers }; delete h["content-length"]; s.writeHead(a.statusCode, h); s.end(Buffer.concat(parts).toString().replace(/<\/body>|$/, '<script src="/__drive.js"></script>$&')); }); });
    r.on("error", (e) => { s.writeHead(502); s.end(String(e)); }); q.pipe(r);
  }).listen(port, "127.0.0.1");
}
function pump() { if (!queue || !waiting) return; const { s, t } = waiting; waiting = null; clearTimeout(t); s.setHeader("content-type", "application/json"); s.end(JSON.stringify(queue)); queue = null; }
const js = (script, ...args) => new Promise((yes, no) => { const k = ++n; const t = setTimeout(() => { jobs.delete(k); no(new Error("no answer from the page: " + script.slice(0, 80))); }, 25000);
  jobs.set(k, { yes: (v) => { clearTimeout(t); yes(v); }, no: (e) => { clearTimeout(t); no(e); } }); queue = { n: k, script, args }; pump(); });
const fresh1 = (ms = 60000) => new Promise((yes, no) => { const t = setTimeout(() => no(new Error("the page didn't open")), ms); onNew = () => { clearTimeout(t); yes(); }; });
let udid = "", opened = false, opens = 0;
const openUrl = (u) => new Promise((yes, no) => execFile("xcrun", ["simctl", "openurl", udid, u], { timeout: 120000 }, (e, o, err) => e ? no(new Error("openurl: " + (err || e.message).trim().slice(0, 300))) : yes()));
const go = async (u) => {
  for (let i = 1; ; i++) {
    const v = new URL(u); v.searchParams.set("n", ++opens); want = v.href; const p = fresh1(opened ? 60000 : 90000); p.catch(() => {});
    try { if (!opened) await openUrl(want); else js("setTimeout(() => { location.href = args[0] }, 20)", want).catch(() => {}); await p; opened = true; return; }
    catch (e) { if (i === 5) throw e; log("opening " + want, `try ${i}: ${String(e.message || e).slice(0, 200)}`); opened = false; await sleep(10000); }
  }
};
const OLD = "http://127.0.0.1:4390/", NEW = "http://127.0.0.1:4391/", FIX = "http://127.0.0.1:4392/";
serve(4390, 4180); serve(4391, 4181); serve(4392, 4182); // browsers refuse port 4190

const ready = () => js(`while (!document.querySelector('#sections .card')) await new Promise((r) => setTimeout(r, 50)); await document.fonts.ready;
  await Promise.race([Promise.all([...document.images].map((i) => i.complete ? 0 : new Promise((r) => { i.onload = i.onerror = r; }))), new Promise((r) => setTimeout(r, 8000))]); return 1;`);
const fresh = async (base, q) => { await go(base); await ready(); await js("localStorage.clear()"); await go(base + (q || "")); await ready(); };
const place = () => js("return { y: Math.round(scrollY), h: document.documentElement.scrollHeight }");
const center = (css) => js("document.querySelector(args[0]).scrollIntoView({ block: 'center' })", css);
const click = (css) => js("document.querySelector(args[0]).click()", css);
const shot = (name) => run("xcrun", "simctl", "io", udid, "screenshot", `shots/${name}.png`);
async function step(name, fn) {
  const t = Date.now(); let ok = "done";
  try { await fn(); } catch (e) { ok = "FAILED " + String(e.message || e).slice(0, 700); try { shot("failed-" + name.replace(/\W+/g, "-")); } catch {} }
  log(`step ${name}`, `${ok} (${((Date.now() - t) / 1000).toFixed(1)} s)`);
}

function boot() {
  const list = (w) => JSON.parse(run("xcrun", "simctl", "list", w, "-j"))[w];
  const runtimes = list("runtimes").filter((r) => r.isAvailable && /^iOS/.test(r.name)); log("iOS versions here", runtimes.map((r) => `${r.name} ${r.buildversion}`).join(", "));
  const num = (v) => v.split(".").reduce((a, x, i) => a + +x / 1000 ** i, 0), types = list("devicetypes");
  runtimes.sort((a, b) => num(b.version) - num(a.version)); // newest first; one of them can be for a single new iPhone only
  find: for (const name of kind === "iphone" ? ["iPhone 13 mini", "iPhone 12 mini", "iPhone 17e", "iPhone 16e", "iPhone 17"] : ["iPad (A16)", "iPad (10th generation)", "iPad Air 11-inch (M3)", "iPad Air 11-inch (M2)", "iPad Air (5th generation)"]) {
    const t = types.find((x) => x.name === name); if (!t) { log("no such device", name); continue; }
    for (const rt of runtimes) try { udid = run("xcrun", "simctl", "create", "check-" + kind, t.identifier, rt.identifier); log("device", `${name}, ${rt.name} ${rt.buildversion}`); break find; } catch (e) { log("cannot make", `${name} with ${rt.identifier}`); }
  }
  const t = Date.now(); run("xcrun", "simctl", "boot", udid); run("xcrun", "simctl", "bootstatus", udid, "-b"); run("xcrun", "simctl", "ui", udid, "appearance", "dark"); log("booted", `${Math.round((Date.now() - t) / 1000)} s`);
}

async function jumps(which, base, view) {
  await fresh(base); if (view === "year") { await js("document.querySelector('#view [data-view=year]').click()"); await sleep(500); }
  for (const [what, attr] of [["add", "hl"], ["banish", "ban"]]) {
    const id = await js("const c = [...document.querySelectorAll('.sect.rest .card')]; return c[Math.floor(c.length / 2)].dataset.id"), b = `.sect.rest .card[data-id="${id}"] [data-${attr}]`;
    await center(b); await sleep(600); const a = await place(); await click(b); await sleep(700); const z = await place();
    log(`moves, ${which} page, by ${view}, ${what}`, `${z.y - a.y} px (from ${a.y}, page ${a.h} -> ${z.h})`);
  }
  const a = await place(); await click("#undo"); await sleep(700); const z = await place(); log(`moves, ${which} page, by ${view}, Undo`, `${z.y - a.y} px (from ${a.y})`);
}
const RING = "const e = document.activeElement; if (!e || e === document.body) return 'focus on nothing'; const s = getComputedStyle(e); return (e.id || (e.textContent || '').trim().slice(0, 20) || e.className) + ': ' + (!e.matches(':focus-visible') ? 'no outline' : /, 0\\)$|transparent/.test(s.outlineColor) ? 'outline hidden' : 'OUTLINE ' + s.outlineWidth)";
async function looks(which, base, pics) {
  await step(`${which} page: open a car`, async () => { await fresh(base); await js("dispatchEvent(new PointerEvent('pointerdown', { bubbles: true }))"); await click(".sect.rest .card [data-open]"); await sleep(900); log(`${which} page, car opened`, await js(RING)); if (pics) shot(`${kind}-${which}-car`);
    await click('#detail [data-vi="1"]'); await sleep(300); log(`${which} page, other version`, await js(RING)); await click("#dClose"); await sleep(500); });
  await step(`${which} page: compare`, async () => {
    for (const picks of ["corolla11,impreza4", "corolla11,impreza4,golf"]) {
      await fresh(base, `?h=${picks}&c=table`); await sleep(300);
      log(`${which} page, compare ${picks.split(",").length} picks`, await js("const t = document.querySelector('.cmp'), i = t.querySelector('img').getBoundingClientRect(), w = document.querySelector('.cmpwrap').getBoundingClientRect(); return { table: Math.round(t.getBoundingClientRect().width), frame: Math.round(w.width), photo: [Math.round(i.width), Math.round(i.height)] }"));
      if (pics) { await js("scrollTo(0, document.querySelector('.cmpwrap').getBoundingClientRect().top + scrollY - 230)"); await sleep(500); shot(`${kind}-${which}-compare-${picks.split(",").length}`); }
    }
    await js("dispatchEvent(new PointerEvent('pointerdown', { bubbles: true }))"); for (const [name, css] of [["Breakdown", "[data-costcmp]"], ["Only differences", "[data-same]"], ["Collapse", ".sect.hl [data-tog]"], ["Expand", ".sect.hl [data-tog]"], ["Cards", "[data-cmp=cards]"]]) { await click(css); await sleep(250); log(`${which} page, ${name}`, await js(RING)); }
  });
}

(async () => {
  for (const what of [[], ["io"], ["ui"]]) try { log(`simctl help ${what}`, run("xcrun", "simctl", "help", ...what).replace(/\n/g, " | ").slice(0, 3000)); } catch (e) { log("simctl help", e.message); }
  try { log("Xcode", run("bash", "-c", 'xcode-select -p; ls "$(xcode-select -p)/Applications"').replace(/\n/g, " | ")); } catch (e) { log("Xcode", e.message); }
  boot();
  try { run("bash", "-c", 'open "$(xcode-select -p)/Applications/Simulator.app" --args -CurrentDeviceUDID ' + udid); } catch (e) { log("Simulator app", e.message); }
  await step("first page", async () => {
    await sleep(20000); await go(NEW);
    await sleep(6000); shot(`${kind}-first-start`); run("xcrun", "simctl", "terminate", udid, "com.apple.mobilesafari"); await sleep(1500); opened = false; await go(NEW); await sleep(4000); shot(`${kind}-second-start`);
    await ready(); await fresh(NEW);
    log("environment", await js(`const p = document.createElement('div'); p.style.cssText = 'position:fixed;visibility:hidden;padding:env(safe-area-inset-top) env(safe-area-inset-right) env(safe-area-inset-bottom) env(safe-area-inset-left)'; document.body.append(p); const s = getComputedStyle(p).padding; p.remove();
      return { ua: navigator.userAgent, inside: [innerWidth, innerHeight], screen: [screen.width, screen.height], dpr: devicePixelRatio, safeArea: s, dark: matchMedia('(prefers-color-scheme: dark)').matches, scrollAnchoring: CSS.supports('overflow-anchor', 'none'), wide: document.documentElement.scrollWidth, scale: visualViewport.scale, seen: document.visibilityState }`));
    shot(`${kind}-top`);
  });
  if (!taps) for (const view of ["model", "year"]) for (const [which, base] of [["old", OLD], ["new", NEW]]) await step(`jumps, ${which} page, by ${view}`, () => jumps(which, base, view));
  if (!taps) await step("toast and Sections button", async () => { await fresh(NEW); await js("scrollTo(0, 1500)"); await sleep(600); await click(".sect.rest .card [data-ban]"); await sleep(700); shot(`${kind}-toast`); });
  if (!taps) { await looks("new", NEW, true); await looks("fix", FIX, true); }
  const labels = async (tag) => { for (const [which, base] of [["new", NEW], ["fix", FIX]]) await step(`${tag}labels, ${which} page`, async () => {
    await fresh(base); await js("if (document.querySelector('#fold').getAttribute('aria-expanded') === 'false') document.querySelector('#fold').click()");
    await js("for (const [i, v] of [['safe', 'Med'], ['rel', 'Med'], ['sort', 'costins']]) { const e = document.getElementById(i); e.value = v; e.dispatchEvent(new Event('change', { bubbles: true })); }"); await sleep(400);
    await js("document.querySelector('.filters').scrollIntoView({ block: 'center' })"); await sleep(500); shot(`${kind}-${tag}${which}-labels`);
    log(`${tag}label boxes, ${which} page`, await js("return [...document.querySelectorAll('.filters select')].map((e) => { const r = e.getBoundingClientRect(); return [e.id, Math.round(r.width), Math.round(r.top)]; })"));
  }); };
  if (!taps) await labels("");
  if (!taps) await step("reload, and Back from another page", async () => {
    await fresh(NEW); await js("scrollTo(0, 2400)"); await sleep(1500); const a = await place(); want = null; let p = fresh1(); js("setTimeout(() => location.reload(), 20)").catch(() => {}); await p; await ready(); await sleep(800); log("reload", `${(await place()).y - a.y} px (from ${a.y})`);
  });
  if (!taps) await step("sideways", async () => {
    run("osascript", "-e", 'tell application "Simulator" to activate', "-e", "delay 1", "-e", 'tell application "System Events" to key code 123 using command down'); await sleep(3000);
    await fresh(NEW); log("sideways", await js("return [innerWidth, innerHeight]")); shot(`${kind}-land-top`);
    await labels("land-"); await looks("land-new", NEW, true); await looks("land-fix", FIX, true);
    for (const [which, base] of [["old", OLD], ["new", NEW]]) await step(`sideways jumps, ${which} page`, () => jumps(which, base, "model"));
    run("osascript", "-e", 'tell application "System Events" to key code 124 using command down'); await sleep(2500);
  });
  if (kind === "iphone") await step("driven by Safari's own WebDriver", async () => {
    const d = spawn("safaridriver", ["-p", "4444", "--diagnose"], { stdio: "inherit" }); process.on("exit", () => d.kill()); await sleep(2500);
    const wd = async (method, path, body, ms = 60000) => { const r = await fetch("http://127.0.0.1:4444" + path, { method, headers: { "content-type": "application/json" }, body: body ? JSON.stringify(body) : undefined, signal: AbortSignal.timeout(ms) }); const j = await r.json(); if (!r.ok) throw new Error(`${method} ${path}: ${r.status} ${JSON.stringify(j.value).slice(0, 400)}`); return j.value; };
    let S = ""; for (const caps of [{ platformName: "iOS", "safari:useSimulator": true, "safari:deviceUDID": udid }, { platformName: "iOS", "safari:useSimulator": true }, { platformName: "iOS", "safari:deviceUDID": udid }]) { try { const v = await wd("POST", "/session", { capabilities: { alwaysMatch: { browserName: "safari", ...caps } } }, 75000); S = v.sessionId; log("session", v.capabilities); break; } catch (e) { log("no session with " + JSON.stringify(caps), e.message); } }
    if (!S) { try { log("WebDriver logs", run("bash", "-c", "tail -c 2500 $(ls -t ~/Library/Logs/com.apple.WebDriver/* | head -1)").replace(/\n/g, " | ")); } catch (e) { log("WebDriver logs", e.message); } return; }
    const ex = (script) => wd("POST", `/session/${S}/execute/sync`, { script, args: [] });
    const tap = (x, y) => wd("POST", `/session/${S}/actions`, { actions: [{ type: "pointer", id: "p1", parameters: { pointerType: "touch" }, actions: [{ type: "pointerMove", duration: 0, x: Math.round(x), y: Math.round(y), origin: "viewport" }, { type: "pointerDown", button: 0 }, { type: "pointerUp", button: 0 }] }] });
    const v = () => ex("return { scale: +visualViewport.scale.toFixed(3), width: Math.round(visualViewport.width), left: Math.round(visualViewport.offsetLeft), y: Math.round(scrollY), focus: document.activeElement.id }");
    const load = async (port, q = "") => { await wd("POST", `/session/${S}/url`, { url: `http://127.0.0.1:${port}/${q}` }); for (let i = 0; i < 40 && !(await ex("return document.querySelectorAll('#sections .card').length && document.fonts.status === 'loaded'")); i++) await sleep(250); await sleep(700); };
    const at = async (q, block = "center") => { await ex(`${q}.scrollIntoView({ block: '${block}' })`); await sleep(500); return ex(`const r = ${q}.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]`); };
    const one = (css) => `document.querySelector(${JSON.stringify(css)})`;
    const seen = "const t = document.getElementById('toast'), r = t.getBoundingClientRect(); return { hidden: t.hidden, text: t.textContent, top: Math.round(r.top), bottom: Math.round(r.bottom), inside: innerHeight, seen: Math.round(visualViewport.height) }";
    for (const port of [4181, 4182]) await step(`taps on ${port}`, async () => {
      await load(port); await ex("localStorage.clear()"); await load(port);
      let c = await at(one("#fold")); await tap(...c); await sleep(700); log(`${port} Show filters tapped`, await ex("return document.querySelector('#fold').textContent.trim()"));
      c = await at(one("#safe")); log(`${port} before the dropdown`, await v()); await tap(...c); await sleep(1500); log(`${port} dropdown open`, await v()); shot(`${kind}-${port}-dropdown`);
      await tap(190, 620); await sleep(1500); log(`${port} dropdown closed`, { ...(await v()), ring: await ex(RING) }); shot(`${kind}-${port}-dropdown-closed`);
      c = await at(one('#view [data-view="year"]')); await tap(...c); await sleep(900); log(`${port} By year tapped`, await ex("return document.querySelector('#count').textContent + ', ' + document.querySelectorAll('#sections .card').length + ' cards'"));
      c = await at(one('#view [data-view="model"]')); await tap(...c); await sleep(900);
      c = await at(one(".sect.rest .card [data-open]")); const y = await ex("return Math.round(scrollY)"); await tap(...c); await sleep(1200); log(`${port} car opened by a tap`, { ring: await ex(RING), open: await ex("return document.querySelector('#detail').open") }); shot(`${kind}-${port}-tap-car`);
      c = await ex("const r = document.querySelector('#dClose').getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]"); await tap(...c); await sleep(900); log(`${port} car closed by a tap`, { ring: await ex(RING), open: await ex("return document.querySelector('#detail').open"), moved: (await ex("return Math.round(scrollY)")) - y });
      c = await at(one(".sect.hl [data-tog]")); await tap(...c); await sleep(700); log(`${port} Collapse tapped`, await ex(RING)); shot(`${kind}-${port}-tap-collapse`);
    });
    for (const port of [4180, 4181]) await step(`bookmark and banish on ${port}`, async () => {
      await load(port); await ex("localStorage.clear()"); await load(port);
      for (const view of ["model", "year"]) { if (view === "year") { await tap(...(await at(one('#view [data-view="year"]')))); await sleep(900); }
        for (const what of ["hl", "ban"]) { const q = `(() => { const c = [...document.querySelectorAll('.sect.rest .card')]; return c[Math.floor(c.length / 2)]; })().querySelector('[data-${what}]')`; const c = await at(q), a = await ex("return [Math.round(scrollY), document.querySelectorAll('.sect.rest .card').length]");
          await tap(...c); await sleep(800); if (what === "ban") { log(`${port} toast`, await ex(seen)); await ex("const t = document.getElementById('toast'); setInterval(() => { t.hidden = false; }, 30)"); } await sleep(400);
          const z = await ex("return [Math.round(scrollY), document.querySelectorAll('.sect.rest .card').length]"); log(`${port} real tap on ${what}, by ${view}`, `moved ${z[0] - a[0]} px (from ${a[0]}), cars in the list ${a[1]} -> ${z[1]}`); if (what === "ban") shot(`${kind}-${port}-toast-${view}`); } } });
    await step("Sections button above the toolbar", async () => { await load(4181); await ex("scrollTo(0, 2500)"); await sleep(500); await ex("scrollTo(0, 2300)"); await sleep(900); const r = await ex("const b = document.querySelector('#jumpbtn'), r = b.getBoundingClientRect(); return { away: b.classList.contains('away'), top: Math.round(r.top), bottom: Math.round(r.bottom), inside: innerHeight }"); log("Sections button", r); shot(`${kind}-sections`); });
    await wd("DELETE", `/session/${S}`).catch(() => {});
  });
  process.exit(0);
})().catch((e) => { log("stopped", String(e.stack || e)); process.exit(1); });
