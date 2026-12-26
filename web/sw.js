// Driver Decider service worker: lets the site open as an installed app and work offline.
// tools/build_sw.py fills in VERSION (a hash of every file in site/) and PRECACHE, so any deploy that changes
// a file also changes this script, and the browser swaps in a fresh cache.
// The page and its car data (index.html, data.js) are fetched from the network first, so an app that is online
// always shows the newest cars; the saved copy is used only when the network fails or takes over 4 seconds.
const VERSION = "__VERSION__";
const PRECACHE = __PRECACHE__;
const CACHE = "dd-" + VERSION;
const FRESH = ["", "index.html", "data.js", "manifest.webmanifest"]; // network first
const scopeUrl = new URL("./", self.registration.scope).href;
const rel = (url) => (url.startsWith(scopeUrl) ? url.slice(scopeUrl.length).split(/[?#]/)[0] : null);

// "no-cache" asks the site whether the browser's own copy of a file is still the newest and downloads it only if not, so
// a first visit doesn't download every photo a second time
self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(PRECACHE.map((p) => new Request(p, { cache: "no-cache" })))).then(() => self.skipWaiting()));
});
self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys().then((ks) => Promise.all(ks.filter((k) => k.startsWith("dd-") && k !== CACHE).map((k) => caches.delete(k)))).then(() => self.clients.claim()));
});

// network first, with a time limit; a late network answer still refreshes the saved copy
function fresh(req, key) {
  return caches.open(CACHE).then((c) => {
    // fetched by address, because a navigation request cannot be copied with options
    const net = fetch(req.url, { cache: "no-cache" }).then((r) => { if (r.ok) c.put(key, r.clone()); return r; });
    const late = new Promise((res) => setTimeout(res, 4000)).then(() => c.match(key));
    const saved = net.catch(() => c.match(key));
    return Promise.race([saved, late.then((m) => m || saved)]).then((r) => r || net);
  });
}
// saved copy first (photos, fonts, icons); anything not saved yet is fetched and kept
function stored(req) {
  return caches.open(CACHE).then((c) => c.match(req, { ignoreSearch: true }).then((m) => m || fetch(req).then((r) => { if (r.ok) c.put(req, r.clone()); return r; })));
}

self.addEventListener("fetch", (e) => {
  const req = e.request;
  if (req.method !== "GET") return;
  const p = rel(req.url);
  if (p === null) return; // other sites (NHTSA, KBB, CarGurus...) go straight to the network
  if (req.mode === "navigate") return e.respondWith(fresh(req, "./")); // any address in the app opens the saved page
  if (FRESH.includes(p)) return e.respondWith(fresh(req, p));
  if (/\.(xlsx|csv)$/.test(p)) return; // downloads always come from the site
  e.respondWith(stored(req));
});

// an installed app asks for every photo, so car details open offline too
self.addEventListener("message", (e) => {
  if (e.data !== "warm") return;
  e.waitUntil(fetch("photos.json", { cache: "no-cache" }).then((r) => r.json()).then((list) => caches.open(CACHE).then((c) =>
    Promise.all(list.map((p) => c.match(p).then((m) => m || c.add(p).catch(() => {}))))
  )).catch(() => {}));
});
