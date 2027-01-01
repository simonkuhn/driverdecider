# Driver Decider

A one-page site that shows the used cars from the "First car comparison" sheet as cards, built for iPhone first.
It is published with GitHub Pages and is meant to live at **driverdecider.zombe.es**.

- One card per car generation, or one per model year with the By model / By year switch. Top Picks carry a gold star.
- Tap a card for every version (year and trim) with price, 5-year cost, insurance, MPG, safety and reliability ratings,
  and links to KBB, NHTSA, IIHS, Consumer Reports, RepairPal, Carsurvey and a CarGurus search for that model and year.
- Dropdowns for shape, drivetrain, fuel type, safety level, reliability, sort and a price cap.
- Add a car to My Picks (bookmark) to keep it at the top and compare your picks in a table, or banish it to get it out
  of the list. Both are kept in the browser's local storage (`driverdecider.v1`). A first visit starts with the
  Impreza and Corolla in My Picks.

## Layout

| Path | What it is |
| --- | --- |
| `web/page.html` | The page itself: HTML, CSS and JS in one file, no build step or framework. |
| `site/` | What GitHub Pages publishes: `index.html` (made from `web/page.html`), `data.js`, `img/`, `fonts/`. |
| `site/fonts/` | The site's two typefaces, League Gothic and Instrument Sans, with their license (see Fonts below). |
| `data/sheet-rows.json` | The Comparison tab's cells, as read from the Google Sheet. |
| `data/cards.json` | The Cards tab (one card per car generation: titles, link slugs, photo links) plus the photo files made for it. |
| `data/added-rows.json`, `data/added-cars.json` | The Add a car tab as read from the sheet, and the looked-up values for those cars (see `tools/added_cars.py`). |
| `data/gaps.json` | Missing data found at the last update; `data/known-gaps.json` lists blanks that are on purpose. |
| `tools/import_sheet.py` | Reads the Google Sheet (as .xlsx), checks it, copies new photos, then runs `build_data.py`. |
| `tools/build_data.py` | Groups the rows into cards and writes `site/data.js` (rules in `tools/sitedata.py`). |
| `tools/export_sheet.py` | Writes the current data as an .xlsx laid out for the Google Sheet (to start or rebuild the sheet). |
| `tools/report_gaps.py` | Keeps the "Missing data on the site" issue up to date. |
| `tools/ping_check.py`, `data/ping-check.json` | Notices when the sheet stops telling the site about edits (see When the sheet stops pinging), and what it noted. |
| `tools/check_links.py`, `tools/site_links.js` | Checks the outside links on the car pages and keeps the "Broken links on the site" issue up to date. |
| `.github/workflows/check-links.yml` | Runs the link check every Monday, when an update from the sheet changes a link, and on demand. |
| `.github/workflows/sheet-sync.yml` | On a ping from the sheet, and daily: reads the sheet and publishes any change. |
| `tools/google-sheet/ping-site.gs` | The Apps Script in the Google Sheet that pings the workflow after an edit. |
| `tools/build_page.py` | Wraps `web/page.html` into `site/index.html`, then runs `build_sw.py`. |
| `web/sw.js`, `tools/build_sw.py` | The offline service worker. `build_sw.py` writes `site/sw.js` with a hash of every file in `site/`, so each deploy that changes data or photos makes browsers and installed apps refresh their saved copy. They download only the files that changed. |
| `site/manifest.webmanifest` | Lets the site be added to a Home Screen or Dock and open full screen like an app. |
| `.github/workflows/pages.yml` | Publishes `site/` to GitHub Pages on every push to `main`. |
| `tests/`, `.github/workflows/tests.yml` | The checks run on every pull request (see Tests below). |
| `.github/pr-review/`, `.github/workflows/pr-review.yml` | The automatic code review of every pull request: Claude Haiku keeps one comment on it with the bugs it finds, and blocks nothing. `review.py` is a copy (its first lines say of what); `project.md` is what it is told about this site. |

## Updating the cars: the Google Sheet

The car data lives in a Google Sheet, and anyone who can edit the sheet can change the site.

- A script in the sheet (`tools/google-sheet/ping-site.gs`, installed under Extensions > Apps Script) starts
  `sheet-sync.yml` a minute after an edit, and the sheet's Driver Decider > Update site now menu does it at once.
  The workflow also runs once a day as a backup. It downloads the sheet, and if anything changed it commits the new
  data to `main` and deploys. The script's GitHub token (script property `GITHUB_TOKEN`) is fine-grained and can
  only use Actions on this repository: sheet editors can see it.
- The sheet's link is in the repository secret `GOOGLE_SHEET_URL` (Settings > Secrets and variables > Actions), never
  in the code. The sheet is shared as "Anyone with the link: Viewer" so the workflow can read it without a Google
  account. Anyone who has the link can read every column, so keep nothing secret in the sheet.
- Tabs: **Comparison** (one row per model year and trim) and **Cards** (one row per card). The sheet's "How to edit"
  tab explains the columns. A row lands on the card whose Brand and Model match it.
- Columns added to the Comparison tab show on each car's detail view under "More about this car". A column whose
  name starts with `#` is not copied to the site or `data.js`.
- An optional column named `Priced trim` says which version the KBB price is for (such as `LX, 4-door sedan`). It
  shows under the price as "Priced as ..." instead of under "More about this car".
- An optional column named `Priced miles` gives the mileage that price is for (a number such as `139000`). The page
  shows it as the car's Est. miles. A row without it shows 12,000 miles a year since the model year instead.
- Photos: paste a link in the Cards tab (Wikimedia Commons page, Google Drive file shared with anyone with the link,
  or an image URL). The workflow copies and resizes it into `site/img`. Blank keeps the current photo; a new card
  without one gets a plain gray picture.
- Safety checks: if a tab or a known column is missing, or the Comparison tab has under half the rows the site has,
  nothing changes and the issue says why. A single row without a price, year or matching card, or for a car and version
  that another row already has, is left off the site and listed in the issue, and the rest still goes live.
- Cells are read as they were meant, however they were typed (`read` in `tools/sitedata.py`): the price `$10,090` typed as
  text is a number, `Medium` is the level `Med`, a ticked checkbox under Top pick is `Yes`, and a formula that doesn't
  work out (`#DIV/0!`) counts as an empty cell.
- **Adding a car: the Add a car tab.** One row per model year with only Brand, Model, Year, Trim and Body style
  (plus, when known, the Consumer Reports scores, a Summary, Top pick and Notes), under those names in row 1, one name
  per cell. The rest is looked up later and kept in `data/added-cars.json`, which the sheet sync never overwrites;
  `tools/added_cars.py` explains its format and, run on its own, lists the cars waiting with a template for each. The
  site works out Est. miles, fuel and 5-year cost, the reliability, safety and power levels and the links, so nobody
  copies formulas or card codes. A car goes on the site once its lookup has a price, description, size, fuel type and
  MPG; until then the missing-data issue lists it as waiting. A cell typed on the Add a car tab (under a Comparison
  column's name) beats the lookup, and a Comparison row for the same car and trim beats the Add a car row.
- No car typed there is skipped silently. Small slips are read as they were meant: a tab named `Add car`, a `Make`
  column, all the names pasted into one cell. What can't be read (missing column names, a column the site doesn't
  have, a range of years, the same car twice) is a line in the missing-data issue.
- After adding a lookup to `data/added-cars.json`, run `python3 tools/build_data.py` and commit `site/data.js` too if
  it changed: the tests compare the two. The change on `main` starts the sheet sync, so the car goes live within minutes.
- Missing data: after each run the issue "Missing data on the site" lists empty cells (RepairPal, KBB, CR, Geico...).
  GitHub emails when new gaps appear. It closes itself when nothing is missing. The same issue tells when the sheet
  could not be used and when its pings have stopped.
- Scheduled workflows stop after 60 days without a commit to the repository; GitHub emails before that, and
  re-enabling it is one click under Actions.

To start the sheet from the current data: `python3 tools/export_sheet.py driver-decider-sheet.xlsx`, upload it to
Google Drive, open it with Google Sheets (File > Save as Google Sheets), share it, and put its link in the secret.

### When the sheet stops pinging

The pings stop without a word when the script's GitHub token ends or when the script loses its trigger. Edits then go
live with the daily run only. Each run of `sheet-sync.yml` checks for this: when it finds an edit and the sheet has not
pinged in the day before, it notes the time in `data/ping-check.json`. If no ping has come by the next daily run either,
the issue "Missing data on the site" says so. The next ping takes the warning away.

To fix it, pick Driver Decider > Update site now in the sheet.

- **It says it could not reach GitHub:** the token has ended, and GitHub can't restore one that has. Make a new one with
  [this form](https://github.com/settings/personal-access-tokens/new?name=Driver+Decider+sheet&target_name=simonkuhn&expires_in=366&actions=write).
  The link fills it in for a year; without it GitHub proposes 30 days. Under Repository access choose Only select
  repositories, then `driverdecider`, and press Generate token. In the sheet, open Extensions > Apps Script > Project
  Settings and put the new token in the script property `GITHUB_TOKEN`. Then pick Update site now again.
- **It says the site will update:** the token works. If edits still don't go live within minutes, open Extensions > Apps
  Script and run `setUp` once: it puts the trigger back.

A run started by hand on GitHub looks like a ping, so it takes the warning away too. An edit made by another script or
through Google's API never sends a ping: Google starts no trigger for those.

## Changing the page

Change `web/page.html`, then run `python3 tools/build_page.py`, commit and push to `main`.
The Pages workflow runs `tools/build_page.py` again (so the published page always comes from `web/page.html`)
and deploys it in about a minute.

The cost breakdown on the page uses the sales tax, license fee, repair factor, miles a year and fuel prices written
in `web/page.html` (`COST_PARTS`, `costTip`). `tools/sitedata.py` holds the same figures and, at each update from the
sheet, adds a line to the "Missing data on the site" issue if the sheet's 5-year cost or fuel cost no longer follows
from them, or if a row's description names a different generation than its card.

### Fonts and the first view

The two typefaces come from this site, so the first view doesn't wait for another server. The files in `site/fonts/`
are the ones Google Fonts serves (downloaded December 25, 2026); the page's `@font-face` rules follow Google's
stylesheet. The `-ext` files hold accented letters beyond Western European ones (such as Š or ő) and are downloaded
only when the page shows one. Both typefaces are under the SIL Open Font License, whose text is next to the files; the
rest of this repository is under `LICENSE`.

The order of the page's `<link rel="preload">` lines is the order the files arrive in: the wordmark's font, the cars,
the text font. The page never waits for a font (text shows in a stand-in until its own arrives), but it does wait for
`data.js`, which is loaded before anything is drawn: filters, cards and footer then appear together, already in place.

## Link check

`.github/workflows/check-links.yml` runs `tools/check_links.py` every Monday, after an update from the sheet that
changes any link (a new car, year or link slug), after a change to the page on `main`, and on demand (Actions > Check outside links > Run
workflow). It checks every outside link on the car pages: KBB, NHTSA, IIHS, Consumer Reports, RepairPal, CarGurus
and Carsurvey.

- The links are made by the page's own link code (`tools/site_links.js` reads it out of `web/page.html`), so the
  check can't drift from what visitors get.
- nhtsa.gov turns scripts away, so NHTSA links are checked through `api.nhtsa.gov`: the model name in the link must be
  one NHTSA lists for that year and make. A wrong name there shows "something went wrong" in a browser, not a 404.
- A link is called broken only on a clear answer: "not found", KBB sending it on to another year or to its car finder,
  or CarGurus not knowing the car id. A site that turns the check away is counted as "could not check" and never
  reported as broken; the run's summary page shows how many links per site were checked.
- From GitHub's machines, KBB and CarGurus turn the check away (403 and 406, seen 2026-12-24), so the weekly run
  covers NHTSA, IIHS, Consumer Reports, RepairPal and Carsurvey. From most other machines those two answer:
  `python3 tools/check_links.py kbb cargurus`.
- Carsurvey has no https (its secure address refuses connections), so the page links to it over plain http.
- Broken links go on the issue "Broken links on the site", assigned to the repository owner, with the Cards tab cell
  to fix. It gets a comment only when another link breaks and closes itself when all work again.
- `data/known-link-problems.json` lists links to leave out of the check (`[{"url": "...", "why": "..."}]`), for a
  link the check gets wrong.

## Tests

`.github/workflows/tests.yml` runs two checks on every pull request and push to `main`:

- **data** (`tests/test_data.py`, Python only): the build rules in `tools/sitedata.py` and `tools/added_cars.py`
  (which card a row goes on, asking prices, Safety and Reliability levels, reading the Add a car tab and which value
  wins there), the 5-year cost math, that `web/page.html` uses the same cost figures as `tools/sitedata.py`, and that
  `site/data.js` is what `tools/build_data.py` makes from `data/`.
- **data** also runs `tests/test_links.py`: the rules of the link check (above) against made-up answers, and that
  every kind of outside link the page makes is one the check covers. It does not go on the network.
- **data** also runs `tests/test_report_gaps.py`: what counts as newly missing, and so sends an email.
- **data** also runs `tests/test_ping_check.py`: which changes in the sheet count as an edit, and when an edit that came
  without a ping is told.
- **data** also runs `tests/test_sw.py`: the offline worker lists each file with its hash, and a changed photo changes
  its version.
- **data** also runs `tests/test_page.py`: the files the page's head asks for are in `site/`, and each early download is
  one the page uses.
- **site** (`tests/e2e`, Playwright): the page as the deploy builds it from `web/page.html`, in Chromium at iPhone 13
  mini and desktop sizes, and in WebKit at iPhone 13 mini size. WebKit is Safari's engine; this is a test build of it,
  close to Safari on an iPhone but not the same. Cards, By year, filters and sorting; opening a car, on which version,
  Back and links to a car; My Picks, Banished, year cards and Undo; the page staying where it was scrolled to when the
  list changes; shared links (the banner, a visitor's own picks left alone until Save as mine, tracking tags and
  mistyped links); the 5-year cost breakdown with and without insurance; how the page loads (nothing from other sites, no
  waiting for the fonts, nothing half-done until the cars arrive); and the offline copy (fonts saved, each photo
  downloaded once on a first visit, and after an update of the site only the changed ones).

The tests don't depend on which cars the sheet holds or what they cost: number checks use the made-up cars in
`tests/fixtures/data.js`. Run them locally with:

```
python3 -m unittest discover -s tests      # data
npm ci && npx playwright install chromium webkit  # once
npx playwright test                         # site (serves a built copy with tests/serve.py; the checkout is not changed)
```

## As an app (PWA)

The site can be installed: Share > Add to Home Screen on iPhone, File > Add to Dock in Safari on a Mac, or the
install button in Chrome's address bar. It opens full screen and works offline. The page and `data.js` always
come from the network first (the saved copy is used offline or after 4 seconds), so new car data shows on the
next launch after a deploy. An installed app also saves the larger detail photos; a browser tab saves only the
card photos. On iPhone a Home Screen app keeps its own storage, separate from Safari, so picks made in Safari
don't carry over.

## Hosting on GitHub Pages (one time)

1. In this repository: Settings > Pages > Build and deployment > Source: **GitHub Actions**.
   The first push to `main` (or Actions > Deploy to GitHub Pages > Run workflow) publishes it at
   `https://simonkuhn.github.io/driverdecider/`.
2. At the DNS host for zombe.es, add one record: CNAME `driverdecider` to `simonkuhn.github.io`
   (the target has no `/driverdecider` part and no `https://`).
3. Back in Settings > Pages, set Custom domain to `driverdecider.zombe.es` and save. When the DNS check passes,
   tick **Enforce HTTPS** (the certificate can take up to an hour to appear).
4. Recommended: verify zombe.es under your GitHub account's Settings > Pages > Verified domains (a TXT record),
   so no one else can point a GitHub Pages site at it.

With a custom domain set in Settings, an Actions-deployed site needs no `CNAME` file. All paths in `site/` are
relative, so the page works both at `simonkuhn.github.io/driverdecider/` and at `driverdecider.zombe.es`.
