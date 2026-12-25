"""Check the outside links on the car pages (KBB, NHTSA, IIHS, Consumer Reports, RepairPal, CarGurus, Carsurvey).

    python3 tools/check_links.py                  # prints what it finds (add site names, such as nhtsa kbb, to check only those)
    GITHUB_TOKEN=... GITHUB_REPOSITORY=owner/repo python3 tools/check_links.py --issue

- The links come from tools/site_links.js, which runs the page's own link code over site/data.js.
- NHTSA answers scripts with 403, so its links are checked through api.nhtsa.gov instead: the model name in the link
  must be one NHTSA lists for that year and make (the same names its vehicle pages use).
- Other sites are fetched like a browser would. A link counts as broken only on a clear answer: 404 or 410, KBB
  sending the link on to a page for another year or to its car finder (what it does with a model or year it doesn't
  have), or CarGurus sending it back to itself without end (what it does with a car id it doesn't know). A site that
  blocks scripts (403, 429, a "verification" page, no answer) is counted as "could not check", never as broken.
- With --issue, keeps the "Broken links on the site" issue up to date: opens it (assigned to the repository owner)
  when a link is broken, comments only when a link newly breaks, and closes it when all are fixed. A run for some
  sites only leaves what the issue says about the others.
- data/known-link-problems.json lists links to leave out ([{"url": ..., "why": ...}]), for a link the check gets wrong.
"""
import collections, concurrent.futures as cf, html, json, os, re, subprocess, sys, time, urllib.parse, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TITLE = 'Broken links on the site'
MARK = '<!-- links:'
UA = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36'
SITES = {  # site -> (name on the page, the Cards tab column that makes the link)
    'kbb': ('Kelley Blue Book', 'KBB model slug (or Model (link slug) when blank)'),
    'nhtsa': ('NHTSA', 'NHTSA model'),
    'iihs': ('IIHS', 'IIHS slug'),
    'cr': ('Consumer Reports', 'CR model slug (or Model (link slug) when blank)'),
    'repairpal': ('RepairPal', 'Make (link slug) and Model (link slug)'),
    'cargurus': ('CarGurus', 'CarGurus id'),
    'carsurvey': ('Carsurvey', 'Carsurvey slug and Carsurvey years'),
}
PAUSE = 1.5  # seconds between two requests to the same site
GIVE_UP = 4  # a site that turns away this many links in a row is not asked about the rest


def links(data='site/data.js'):
    p = subprocess.run(['node', os.path.join(ROOT, 'tools/site_links.js'), os.path.join(ROOT, data)], capture_output=True, text=True)
    if p.returncode: sys.exit(f'tools/site_links.js could not list the links (exit code {p.returncode}):\n{p.stderr}')
    return [json.loads(l) for l in p.stdout.splitlines() if l.strip()]


def get(url, tries=2):
    """(status, final url, start of the page) for a browser-like GET that follows redirects. Status 0 = no answer: the
    text is then curl's reason. curl rather than urllib: some sites (KBB) turn away Python's own HTTP client but not curl."""
    for n in range(tries):
        p = subprocess.run(['curl', '-sSL', '--compressed', '--max-time', '25', '-A', UA, '-H', 'Accept-Language: en-US,en;q=0.9',
                            '--max-redirs', '8', '-w', '\n%{http_code} %{url_effective}', url], capture_output=True)
        text, _, tail = p.stdout.decode('utf-8', 'replace').rpartition('\n')
        status, _, final = tail.partition(' ')
        status = int(status) if status.isdigit() else 0
        if not status: text = p.stderr.decode('utf-8', 'replace').strip() or f'curl exit code {p.returncode}'
        if status == 200 or status in (404, 410) or n == tries - 1: return status, final or url, text[:20000]
        time.sleep(5)


def nhtsa_models(year, make, cache={}):
    """(every model name api.nhtsa.gov knows for a year and make, in capitals; what went wrong). It takes three lists, and no
    single one is complete (the 2014 X1 is only in the ratings), so a name is known to be wrong only when all three answered."""
    key = (year, make)
    if key not in cache:
        names, wrong = set(), ''
        m = urllib.parse.quote(make)
        for path, field in [(f'SafetyRatings/modelyear/{year}/make/{m}', 'Model')] + \
                [(f'products/vehicle/models?modelYear={year}&make={m}&issueType={t}', 'model') for t in 'rc']:
            try:
                with urllib.request.urlopen(urllib.request.Request('https://api.nhtsa.gov/' + path,
                                            headers={'User-Agent': 'driverdecider-link-check'}), timeout=40) as r:
                    d = json.load(r)
                names |= {str(x.get(field, '')).upper() for x in d.get('Results') or d.get('results') or []}
            except Exception as e:
                wrong = f'api.nhtsa.gov/{path.split("/")[0]}: {e}'
            time.sleep(0.5)
        cache[key] = names - {''}, wrong
    return cache[key]


def check_nhtsa(l):
    names, wrong = nhtsa_models(l['year'], l['make'].upper())
    if l['nhtsa'].upper() in names: return 'ok', ''
    if wrong: return 'unchecked', f'NHTSA did not answer in full ({wrong})'
    near = sorted(n for n in names if n.split(' ')[0].split('/')[0] == l['nhtsa'].upper().split(' ')[0].split('/')[0]) \
        or sorted(n for n in names if l['nhtsa'].upper()[:2] in n)
    hint = f'; NHTSA\'s {l["year"]} names that look close: {", ".join(near[:6])}' if near else ''
    return 'broken', f'NHTSA has no {l["year"]} {l["make"].upper()} model named "{l["nhtsa"]}"{hint}'


def same_page(a, b):
    pa, pb = urllib.parse.urlsplit(a), urllib.parse.urlsplit(b)
    return pa.netloc.lower() == pb.netloc.lower() and pa.path.rstrip('/').lower() == pb.path.rstrip('/').lower()


def check_web(l):
    status, final, text = get(l['url'])
    if status in (404, 410): return 'broken', f'the page answers "not found" ({status})'
    # CarGurus sends a car id it knows on once (adding makeModelTrimPaths), and one it doesn't back to itself, forever
    if l['site'] == 'cargurus' and 300 <= status < 400 and same_page(l['url'], final):
        return 'broken', 'CarGurus does not know this car id (it keeps sending the link back to itself)'
    if status != 200: return 'unchecked', f'no clear answer ({status or text or "no connection"})'
    low = text.lower()
    if 'verification required' in low or 'captcha' in low[:5000] or 'access denied' in low[:3000]:
        return 'unchecked', 'the site asked for a human check'
    # KBB sends a model or year it doesn't have on to another page (the newest year, or its car finder). A model sold
    # for one year only is sent on too, to a page for that same year, and that is fine: so look at the page title.
    if l['site'] == 'kbb' and not same_page(l['url'], final):
        title = html.unescape((re.search(r'<title[^>]*>([^<]*)', text) or ['', ''])[1]).split('|')[0].strip()
        if str(l.get('year') or '') not in title.split():
            return 'broken', f'KBB has no page for that model and year: it sends the link on to {final} ("{title}")'
    return 'ok', ''


def run(items):
    by_site = collections.defaultdict(list)
    for l in items: by_site[l['site']].append(l)

    def one_site(ls):
        res, refused = [], 0
        for i, l in enumerate(ls):
            if refused >= GIVE_UP:  # the site turns this script away: don't keep knocking
                res.append({**l, 'state': 'unchecked', 'why': 'the site turned the check away'})
                continue
            if i and l['site'] != 'nhtsa': time.sleep(PAUSE)
            state, why = (check_nhtsa if l['site'] == 'nhtsa' else check_web)(l)
            refused = refused + 1 if state == 'unchecked' else 0
            print(f'  {state:9} {l["site"]:10} {l["car"]}', file=sys.stderr, flush=True)
            res.append({**l, 'state': state, 'why': why})
        return res
    with cf.ThreadPoolExecutor(len(by_site) or 1) as ex:
        return [r for rs in ex.map(one_site, by_site.values()) for r in rs]


def findings(results):
    """{key: issue line} for what is broken: one line per link, or one per site when most of a site's links fail at once
    (then the site has changed its addresses or its answers, and no cell in the sheet is to blame)."""
    out = {}
    for site, (name, col) in SITES.items():
        rs = [r for r in results if r['site'] == site]
        bad = [r for r in rs if r['state'] == 'broken']
        if len(bad) >= 5 and len(bad) * 2 >= len(rs):
            r = bad[0]
            out['site:' + site] = (f'- **{name}**: {len(bad)} of its {len(rs)} links fail at once, for example the '
                f'[{r["car"]}]({r["url"]}) one: {r["why"]}. The site has probably changed its addresses, which needs a '
                f'change to the link code in `web/page.html` or to this check, not to the sheet.')
            continue
        for r in bad:
            out[r['url']] = f'- **{r["car"]}**, {name} link ([open it]({r["url"]})): {r["why"]}. Cards tab, card `{r["card"]}`, column {col}.'
    return out


def call(method, path, body=None):
    req = urllib.request.Request('https://api.github.com/repos/' + os.environ['GITHUB_REPOSITORY'] + path, method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={'Authorization': 'Bearer ' + os.environ['GITHUB_TOKEN'], 'Accept': 'application/vnd.github+json',
                 'Content-Type': 'application/json', 'User-Agent': 'driverdecider-link-check'})
    with urllib.request.urlopen(req) as r:
        t = r.read()
        return json.loads(t) if t else None


def report(results, others=()):
    """others = the sites this run was not asked about."""
    found = findings(results)
    unchecked = collections.Counter(r['site'] for r in results if r['state'] == 'unchecked')
    total = collections.Counter(r['site'] for r in results)
    issue = next((i for i in call('GET', '/issues?state=open&per_page=100&creator=github-actions%5Bbot%5D')
                  if i['title'] == TITLE and 'pull_request' not in i), None)
    old = {}
    if issue and MARK in (issue.get('body') or ''):
        try: old = json.loads(issue['body'].split(MARK, 1)[1].split(' -->', 1)[0])
        except ValueError: pass
    # a link reported before that was not checked this time stays on the list: it is not known to be fixed
    state = {r['url']: r['state'] for r in results}
    for k, v in old.items():
        if k not in found and (state.get(k) == 'unchecked' or (k.startswith('site:') and unchecked[k[5:]] * 2 >= total[k[5:]] > 0)
                               or any(k == 'site:' + s or f', {SITES[s][0]} link (' in v for s in others)):
            found[k] = v
    if not found:
        if issue:
            call('POST', f'/issues/{issue["number"]}/comments', {'body': 'All links work again.'})
            call('PATCH', f'/issues/{issue["number"]}', {'state': 'closed'})
        return
    lines = [found[k] for k in sorted(found, key=lambda k: found[k])]
    body = ('These links on the car pages lead nowhere. Each one is made from a cell on the Google Sheet\'s Cards tab: fix '
            'the cell named and the site picks it up within a few minutes. The check runs every Monday and when a sheet '
            'update changes a link; this issue closes itself once every link works. A link that is fine after all can be listed in '
            '`data/known-link-problems.json` to leave it out of the check.\n\n' + '\n'.join(lines) + '\n')
    if unchecked:
        body += '\nSome sites turn away scripts, so these links could not be checked this time: ' + \
            ', '.join(f'{SITES[s][0]} {n} of {total[s]}' for s, n in sorted(unchecked.items())) + '.\n'
    body += f'\n{MARK}{json.dumps(found)} -->\n'
    if not issue:
        call('POST', '/issues', {'title': TITLE, 'body': body, 'assignees': [os.environ['GITHUB_REPOSITORY'].split('/')[0]]})
        return
    if body != issue.get('body'): call('PATCH', f'/issues/{issue["number"]}', {'body': body})
    new = [found[k] for k in sorted(found) if k not in old]
    if new: call('POST', f'/issues/{issue["number"]}/comments', {'body': 'Newly broken:\n' + '\n'.join(new)})


def summary(results):
    """A small table for the workflow run's page: per site, how many links work, are broken, could not be checked."""
    rows = ['| Site | Links | Work | Broken | Could not check |', '| --- | --: | --: | --: | --: |']
    for site, (name, _) in SITES.items():
        c = collections.Counter(r['state'] for r in results if r['site'] == site)
        if c: rows.append(f'| {name} | {sum(c.values())} | {c["ok"]} | {c["broken"]} | {c["unchecked"]} |')
    return '\n'.join(rows) + '\n'


def main():
    only = [a for a in sys.argv[1:] if not a.startswith('--')]
    known = {k['url'] for k in json.load(open(os.path.join(ROOT, 'data/known-link-problems.json')))}
    items = [l for l in links() if (not only or l['site'] in only) and l['url'] not in known]
    results = run(items)
    for state in ('broken', 'unchecked'):
        rs = [r for r in results if r['state'] == state]
        print(f'{len(rs)} {state}')
        for r in rs: print(f'  {r["site"]:10} {r["car"]}: {r["why"]}  {r["url"]}')
    print(f'{sum(r["state"] == "ok" for r in results)} of {len(results)} links work')
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a') as f: f.write(summary(results))
    if '--issue' in sys.argv: report(results, [s for s in SITES if only and s not in only])


if __name__ == '__main__':
    main()
