Driver Decider: a public website, one page, that shows used cars as cards to filter, sort and compare.

- `web/page.html` is the whole page: HTML, CSS and JavaScript in one file, no framework. `tools/build_page.py` makes
  `site/index.html` from it, and GitHub Pages publishes `site/`.
- The cars come from a Google Sheet that more than one person edits. `.github/workflows/sheet-sync.yml` reads it after an
  edit and once a day: `tools/import_sheet.py` checks it, `tools/build_data.py` writes `site/data.js` (rules in
  `tools/sitedata.py`), and the workflow commits the change to `main` and publishes it.
- `web/sw.js` is a service worker: the page can be installed as an app and works offline.
- What a visitor picks, banishes and sets is in the browser's local storage (`driverdecider.v1` and the keys that start
  with it) and in the links they share.
- It is made for an iPhone and dark mode first, and is used on tablets and computers and in light mode too.

Rules of the project:
- The repository, the site and your review are public: no person's name, email address or ZIP code, no link to the sheet
  and no key, in code, data, comments or a workflow's log. Name nobody in the review.
- A sheet that can't be read, or has mistakes in it, never empties or breaks the site: what is online stays, and the
  mistake is said on an issue.
- What a visitor saved and the links they shared keep working after an update.
- The tests don't depend on which cars the sheet has or what they cost.
- Every behavior has a unit test, and the exit code and error output of every program the code calls are checked.
- Every network connection is encrypted, with certificates checked. The exceptions are the links to Carsurvey, which has
  no https, and localhost in tests.
