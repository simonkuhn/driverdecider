// Driver Decider service worker: lets the site open as an installed app and work offline.
// tools/build_sw.py fills in VERSION (a hash of every file in site/) and the file lists, so any deploy that changes
// a file also changes this script, and the browser makes a new offline copy.
// The page and its car data (index.html, data.js) are fetched from the network first, so an app that is online
// always shows the newest cars; the saved copy is used only when the network fails or takes over 4 seconds.
const VERSION = "__VERSION__";
// each file with the start of its SHA-256 hash
const PRECACHE = __PRECACHE__; // saved for every visitor
const PHOTOS = __PHOTOS__; // the larger photos of an open car: saved as cars are opened, or all at once by an installed app
const CACHE = "dd-" + VERSION;
const FRESH = ["", "index.html", "data.js", "manifest.webmanifest"]; // network first
const scopeUrl = new URL("./", self.registration.scope).href;
const rel = (url) => (url.startsWith(scopeUrl) ? url.slice(scopeUrl.length).split(/[?#]/)[0] : null);

async function sha256(r) {
  const h = await crypto.subtle.digest("SHA-256", await r.clone().arrayBuffer());
  return Array.from(new Uint8Array(h), (b) => b.toString(16).padStart(2, "0")).join("");
}
// Makes the new offline copy. A file that hasn't changed is taken from the last one, so after an update of the site only
// the changed files are downloaded. The others are asked for with "no-cache": the browser checks with the site whether
// its own copy is still the newest and downloads it only if not, so a first visit doesn't download every photo twice.
async function save() {
  const c = await caches.open(CACHE);
  await Promise.all(Object.entries({ ...PRECACHE, ...PHOTOS }).map(async ([p, hash]) => {
    const last = await caches.match(p);
    if (last && (await sha256(last)).startsWith(hash)) return c.put(p, last);
    if (last || p in PRECACHE) return c.add(new Request(p, { cache: "no-cache" }));
  }));
}
self.addEventListener("install", (e) => {
  e.waitUntil(save().then(() => self.skipWaiting()));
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
  e.waitUntil(caches.open(CACHE).then((c) =>
    Promise.all(Object.keys(PHOTOS).map((p) => c.match(p).then((m) => m || c.add(p).catch(() => {}))))));
});
