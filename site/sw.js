// Driver Decider service worker: lets the site open as an installed app and work offline.
// tools/build_sw.py fills in VERSION (a hash of every file in site/) and PRECACHE, so any deploy that changes
// a file also changes this script, and the browser swaps in a fresh cache.
// The page and its car data (index.html, data.js) are fetched from the network first, so an app that is online
// always shows the newest cars; the saved copy is used only when the network fails or takes over 4 seconds.
const VERSION = "a44c40128cb6";
const PRECACHE = ["./", "data.js", "manifest.webmanifest", "favicon.svg", "favicon-32.png", "icon-192.png", "icon-512.png", "apple-touch-icon.png", "img/accord-9_card.jpg", "img/acura-ilx_card.jpg", "img/bmw-x1-e84_card.jpg", "img/civic-9_card.jpg", "img/corolla-e140_card.jpg", "img/corolla-e170_card.jpg", "img/golf-mk7_card.jpg", "img/impreza-4_card.jpg", "img/impreza-5_card.jpg", "img/jetta-a6fl_card.jpg", "img/legacy-6_card.jpg", "img/mazda-miata_card.jpg", "img/mazda3-bm-sedan_card.jpg", "img/mazda3-bm_card.jpg", "img/mazda6-gj_card.jpg", "img/mini-r56-s_card.jpg", "img/mini-r56_card.jpg", "img/passat-nms-fl_card.jpg", "img/prius-c_card.jpg", "img/prius-xw30_card.jpg", "img/scion-im_card.jpg", "img/vw-beetle-a5_card.jpg", "img/yaris-xp130_card.jpg"];
const CACHE = "dd-" + VERSION;
const FONTS = "dd-fonts";
const FRESH = ["", "index.html", "data.js", "manifest.webmanifest"]; // network first
const scopeUrl = new URL("./", self.registration.scope).href;
const rel = (url) => (url.startsWith(scopeUrl) ? url.slice(scopeUrl.length).split(/[?#]/)[0] : null);

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(PRECACHE.map((p) => new Request(p, { cache: "reload" })))).then(() => self.skipWaiting()));
});
self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys().then((ks) => Promise.all(ks.filter((k) => k.startsWith("dd-") && k !== CACHE && k !== FONTS).map((k) => caches.delete(k)))).then(() => self.clients.claim()));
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
// saved copy first (photos, icons); anything not saved yet is fetched and kept
function stored(req) {
  return caches.open(CACHE).then((c) => c.match(req, { ignoreSearch: true }).then((m) => m || fetch(req).then((r) => { if (r.ok) c.put(req, r.clone()); return r; })));
}
// Google Fonts: answer from the saved copy and refresh it in the background
function font(req) {
  return caches.open(FONTS).then((c) => c.match(req).then((m) => {
    const net = fetch(req).then((r) => { if (r.ok || r.type === "opaque") c.put(req, r.clone()); return r; });
    return m ? (net.catch(() => {}), m) : net;
  }));
}

self.addEventListener("fetch", (e) => {
  const req = e.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  if (url.hostname === "fonts.googleapis.com" || url.hostname === "fonts.gstatic.com") return e.respondWith(font(req));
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
