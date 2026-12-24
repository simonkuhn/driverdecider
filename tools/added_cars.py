"""Cars added on the Google Sheet's "Add a car" tab.

The person adding a car types only Brand, Model, Year, Trim and Body style (and, when they have them, the
Consumer Reports scores and a summary). Everything else is looked up later and kept in data/added-cars.json,
which the sheet sync never overwrites. The site works out the rest (costs, levels, links), so nobody copies
formulas or card codes. A car goes on the site once its lookup has a price; until then the missing-data issue
lists it as waiting.

    python3 tools/added_cars.py          # list the cars waiting to be looked up, with a template for each

Files:
- data/added-rows.json: the "Add a car" tab as last read from the sheet (written by import_sheet.py).
- data/added-cars.json: the looked-up values, edited by hand or by an assistant, never by the sync:
    {"cards": [ {a card, same keys as data/cards.json's Cards tab fields} ],
     "cars":  [ {"brand", "model", "year", "trim": what the tab says, so the entry finds its row,
                 "card": card id (a Cards tab card or one in "cards"),
                 "values": {Comparison column name: value}} ]}

Which value wins, from weakest to strongest: the lookup, then what the site works out from it, then any cell
on the Add a car tab. So a person can correct anything by adding a column with the Comparison column's name to
the Add a car tab, or by moving the car to the Comparison tab (a Comparison row for the same car wins outright).
"""
import datetime, json, os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
import sitedata as S

TAB = 'Add a car'
ROWS = 'data/added-rows.json'
LOOKUPS = 'data/added-cars.json'
# The tab's own columns. Any other column named like a Comparison column overrides that column.
KEYS = ['Brand', 'Model', 'Year', 'Trim', 'Body style']
NEEDED = ['Brand', 'Model', 'Year']
# Worked out by the site, never looked up (where the inputs are there).
DERIVED = ['Est. miles', '5-year cost $', 'Annual fuel $', 'Reliability (High/Med/Low)', 'Safety level (High/Med/Low)',
    'HP per 1,000 lb', 'Power level']
# Given by the person on the Add a car tab, not looked up.
GIVEN = ['CR reliability (0-100)', 'CR owner satisfaction (0-100)', 'Summary', 'Top pick']
# Cells a lookup must have before the car goes on the site.
READY = ['KBB private party $', 'Description', 'Size', 'Gas/Hybrid', 'Combined MPG']


def key(brand, model, year, trim):
    k = lambda v: re.sub(r'\s+', ' ', str(v if v is not None else '').strip().lower())
    y = S.num(year)
    return (k(brand), k(model), str(int(y)) if y else k(year), k(trim))


def read_tab(ws):
    """The Add a car tab as {row number: {column: value}}; an empty or missing tab gives {}."""
    it = ws.iter_rows(values_only=True)
    head = S.header([str(h).strip() if h is not None else None for h in next(it, [])])
    out = {}
    for n, r in enumerate(it, start=2):
        row = {}
        for h, v in zip(head, r):
            if not h or str(h).startswith('#'): continue
            if isinstance(v, str): v = v.strip() or None
            if hasattr(v, 'isoformat'): v = v.isoformat()
            if v is not None: row[h] = v
        if any(row.get(k) is not None for k in KEYS): out[str(n)] = row
    return out


def load(path, empty):
    return json.load(open(path, encoding='utf-8')) if os.path.exists(path) else empty


# ---- what the site works out ----

def est_miles(year, today=None):
    today = today or datetime.date.today()
    days = (today - datetime.date(int(year), 1, 1)).days
    return int(round(days / 365.25 * S.MILES, -3))


def nhtsa_stars(v):
    s = str(v or '')
    return [int(d) for d in re.findall(r'\b([1-5])\b', s)] if 'star' in s else []


def safety_level(nhtsa, iihs):
    """Low = an IIHS Poor or NHTSA under 3 stars; High = an IIHS Top Safety Pick (or +) with no Marginal or Poor and
    NHTSA 4 stars or more everywhere; otherwise Med (also when NHTSA never rated it); 'Not rated' = neither did.
    Only IIHS's original tests count: 'newer side test ...' in the IIHS cell is shown but not counted."""
    i = str(iihs or '').strip()
    counted = re.sub(r'newer side test \w+', '', i)
    stars = nhtsa_stars(nhtsa)
    i_rated = bool(i) and not i.lower().startswith('not rated')
    if not i_rated and not stars: return 'Not rated'
    if 'Poor' in counted or (stars and min(stars) < 3): return 'Low'
    if i.startswith('Top Safety Pick') and 'Marginal' not in counted and stars and min(stars) >= 4: return 'High'
    return 'Med'


def reliability_level(cr):
    v = S.num(cr)
    if v is None: return None
    return 'High' if v >= 61 else 'Med' if v > 20 else 'Low'


def derive(x, today=None):
    """The cells the site works out, from a row's other cells. Leaves out what it can't work out."""
    out = {}
    y = S.num(x.get('Year'))
    if y: out['Est. miles'] = est_miles(y, today)
    mpg = S.num(x.get('Combined MPG'))
    if mpg:
        price = S.FUEL_PRICE['premium' if 'premium' in str(x.get('Gas/Hybrid') or '') else 'regular']
        out['Annual fuel $'] = int(round(S.MILES / mpg * price))
    p = S.num(x.get('KBB private party $'))
    if p is not None:
        f = out.get('Annual fuel $', S.num(x.get('Annual fuel $')) or 0)
        care = (S.num(x.get('Annual repair cost $')) or 0) + (S.num(x.get('Annual maintenance $')) or 0)
        out['5-year cost $'] = int(round(p * (1 + S.TAX + S.YEARS * S.VLF) + S.YEARS * f + S.YEARS * S.REPAIR_X * care))
    r = reliability_level(x.get('CR reliability (0-100)'))
    if r: out['Reliability (High/Med/Low)'] = r
    if not S.blank(x.get('NHTSA stars')) or not S.blank(x.get('IIHS award')):
        out['Safety level (High/Med/Low)'] = safety_level(x.get('NHTSA stars'), x.get('IIHS award'))
    hp, w = S.num(x.get('Horsepower')), S.num(x.get('Curb weight (lb)'))
    if hp and w:
        pw = int(round(hp / w * 1000))
        out['HP per 1,000 lb'] = pw
        out['Power level'] = 'Low' if pw <= 46 else 'Med' if pw <= 55 else 'High'
    return out


# ---- putting the added cars next to the Comparison rows ----

def merge(tab_rows, lookups, cards, comparison, today=None):
    """Returns (rows, problems, extra_cards):
    rows = [(tab row number, row)] ready for the site, each row marked with _tab;
    problems = [(tab row number, row, reason)] for rows not on the site yet;
    extra_cards = the lookup cards those rows need that the Cards tab doesn't have."""
    by_key = {}
    for e in lookups.get('cars', []):
        by_key[key(e.get('brand'), e.get('model'), e.get('year'), e.get('trim'))] = e
    lcards = {c['id']: c for c in lookups.get('cards', []) if c.get('id')}
    tab_ids = {c['id'] for c in cards}
    seen = {(str(x.get('Brand') or '').strip().lower(), str(x.get('Model') or '').strip().lower(), S.num(x.get('Year')),
             str(x.get('Body style') or '').strip().lower()) for _, x in comparison}
    rows, problems, extra = [], [], {}
    for n in sorted(tab_rows, key=int):
        t = tab_rows[n]
        n = int(n)
        miss = [k for k in NEEDED if S.blank(t.get(k))]
        if miss:
            problems.append((n, dict(t, _tab=TAB), 'not on the site: ' + ', '.join(miss) + (' is' if len(miss) == 1 else ' are') + ' empty'))
            continue
        e = by_key.get(key(t.get('Brand'), t.get('Model'), t.get('Year'), t.get('Trim')))
        looked = dict(e.get('values') or {}) if e else {}
        given = {k: v for k, v in t.items() if k not in ('Trim',)}
        if not S.blank(t.get('Trim')) and S.blank(t.get(S.TRIM)): given.setdefault(S.TRIM, t['Trim'])
        base = dict(looked); base.update(given)
        x = dict(looked); x.update(derive(base, today)); x.update(given)
        x['_tab'] = TAB
        if (str(x.get('Brand')).strip().lower(), str(x.get('Model')).strip().lower(), S.num(x.get('Year')),
                str(x.get('Body style') or '').strip().lower()) in seen:
            problems.append((n, x, 'already on the Comparison tab, which is what the site shows: delete this row from the Add a car tab'))
            continue
        lack = [k for k in READY if S.blank(x.get(k))]
        if not e or lack:
            problems.append((n, x, 'waiting to be looked up (specs, safety, price, insurance and photo), then it goes on the site'
                + (f'; the lookup still lacks {", ".join(lack)}' if e and lack else '')))
            continue
        cid = e.get('card')
        if cid and cid not in tab_ids:
            if cid not in lcards:
                problems.append((n, x, f'its lookup names card "{cid}", which is on neither the Cards tab nor in data/added-cars.json')); continue
            extra[cid] = lcards[cid]
        if cid: x['_card'] = cid
        rows.append((n, x))
    return rows, problems, list(extra.values())


def card_entry(c):
    """A lookup card with every Cards tab field, as import_sheet.py's photo step expects."""
    out = {k: '' for _, k in S.CARD_COLUMNS}
    out.update({k: v for k, v in c.items() if v is not None})
    out['contain'] = bool(out.get('contain')) and str(out['contain']).lower() not in ('no', 'false', '0')
    out['csYears'] = [int(y) for y in re.findall(r'\d{4}', str(out.get('csYears') or ''))]
    out['match'] = out.get('match') or out.get('model') or ''
    out['added'] = True
    return out


def main():
    tab = load(ROWS, {})
    lookups = load(LOOKUPS, {'cards': [], 'cars': []})
    cards = S.load_cards()
    _, comp = S.load_rows()
    rows, problems, _ = merge(tab, lookups, [c for c in cards if not c.get('added')], comp)
    print(len(tab), 'rows on the Add a car tab,', len(rows), 'on the site')
    for n, x, why in problems:
        print(f'\nrow {n}: {S.label(x)} {x.get(S.TRIM) or ""} ({x.get("Body style") or "no body style"}): {why}')
        if why.startswith('waiting'):
            print(json.dumps({'brand': x.get('Brand'), 'model': x.get('Model'), 'year': S.num(x.get('Year')) and int(S.num(x['Year'])),
                'trim': x.get(S.TRIM), 'card': '', 'values': {k: None for k in S.COLUMNS + ['Priced trim', 'Priced miles']
                if k not in DERIVED and k not in GIVEN and k not in x}}, indent=1))


if __name__ == '__main__':
    main()
