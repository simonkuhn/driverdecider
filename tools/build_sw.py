"""Write site/sw.js (the offline service worker) from web/sw.js.

VERSION is a hash of every file in site/, so any change to the page, the car data or a photo changes sw.js,
and browsers make a new offline copy on their next visit. Each file is listed with the start of its own hash, so
that they download only the files that changed. The Pages workflow runs this before every deploy, so it never goes
stale; build_page.py runs it too.
"""
import hashlib, json, os

SITE = "site"
SKIP = {"sw.js", "CNAME"}
files = sorted(
    os.path.relpath(os.path.join(d, f), SITE).replace(os.sep, "/")
    for d, _, fs in os.walk(SITE) for f in fs
)
files = [f for f in files if f not in SKIP and not f.startswith(".")]
h = hashlib.sha256()
hashes = {}
for f in files:
    with open(os.path.join(SITE, f), "rb") as fh:
        hashes[f] = hashlib.sha256(fh.read())
    h.update(f.encode() + b"\0" + hashes[f].digest())
hashes["./"] = hashes["index.html"]  # the page is saved under the site's address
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


def listed(names):
    return json.dumps({f: hashes[f].hexdigest()[:12] for f in names})


sw = sw.replace("__VERSION__", version).replace("__PRECACHE__", listed(core + cards)).replace("__PHOTOS__", listed(photos))
open(os.path.join(SITE, "sw.js"), "w", encoding="utf-8").write(sw)
print(f"sw.js version {version}: {len(core) + len(cards)} files saved up front, {len(photos)} photos for installed apps")
