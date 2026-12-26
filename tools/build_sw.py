"""Write site/sw.js (the offline service worker) and site/photos.json from web/sw.js.

VERSION is a hash of every file in site/, so any change to the page, the car data or a photo changes sw.js,
and installed copies of the app swap in a fresh cache on their next visit. The Pages workflow runs this
before every deploy, so it never goes stale; build_page.py runs it too.
"""
import hashlib, json, os

SITE = "site"
SKIP = {"sw.js", "photos.json", "CNAME"}
files = sorted(
    os.path.relpath(os.path.join(d, f), SITE).replace(os.sep, "/")
    for d, _, fs in os.walk(SITE) for f in fs
)
files = [f for f in files if f not in SKIP and not f.startswith(".")]
h = hashlib.sha256()
for f in files:
    h.update(f.encode() + b"\0")
    with open(os.path.join(SITE, f), "rb") as fh:
        h.update(hashlib.sha256(fh.read()).digest())
sw = open("web/sw.js", encoding="utf-8").read()
h.update(sw.encode())
version = h.hexdigest()[:12]

# saved on first visit: the page, its data, fonts, icons and the card photos it shows straight away. The -ext fonts
# (letters few pages need) are saved only if the page asks for one.
core = ["./", "data.js", "manifest.webmanifest", "favicon.svg", "favicon-32.png", "icon-192.png",
        "icon-512.png", "apple-touch-icon.png"]
core = [f for f in core if f == "./" or f in files]
core += [f for f in files if f.startswith("fonts/") and f.endswith(".woff2") and not f.endswith("-ext.woff2")]
cards = [f for f in files if f.startswith("img/") and f.endswith("_card.jpg")]
# fetched when the app is installed (or as each car is opened): the larger detail photos
photos = [f for f in files if f.startswith("img/") and not f.endswith("_card.jpg")]

sw = sw.replace("__VERSION__", version).replace("__PRECACHE__", json.dumps(core + cards))
open(os.path.join(SITE, "sw.js"), "w", encoding="utf-8").write(sw)
open(os.path.join(SITE, "photos.json"), "w", encoding="utf-8").write(json.dumps(photos) + "\n")
print(f"sw.js version {version}: {len(core) + len(cards)} files saved up front, {len(photos)} photos for installed apps")
