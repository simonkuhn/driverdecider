"""Cars added on the Google Sheet's "Add a car" tab.

The person adding a car types only Brand, Model, Year, Trim and Body style (and, when they have them, the
Consumer Reports scores and a summary). Everything else is looked up later and kept in data/added-cars.json,
which the sheet sync never overwrites. The site works out the rest (costs, levels, links), so nobody copies
formulas or card codes. A car goes on the site once its lookup has a price; until then the missing-data issue
lists it as waiting.

    python3 tools/added_cars.py          # list the cars waiting to be looked up, with a template for each

After adding a lookup, run python3 tools/build_data.py and commit site/data.js with it if it changed: the tests of the
pull request compare the two. Once merged, the sheet sync adds the photos and puts the car on the site.

Files:
- data/added-rows.json: the "Add a car" tab as last read from the sheet (written by import_sheet.py).
- data/added-cars.json: the looked-up values, edited by hand or by an assistant, never by the sync:
    {"cards": [ {a card, same keys as data/cards.json's Cards tab fields} ],
     "cars":  [ {"brand", "model", "year", "trim", "body": what the tab says, so the entry finds its row,
                 "card": card id (a Cards tab card or one in "cards"),
                 "values": {Comparison column name: value}} ]}

Which value wins, from weakest to strongest: the lookup, then what the site works out from it, then any cell
on the Add a car tab. So a person can correct anything by adding a column with the Comparison column's name to
the Add a car tab, or by moving the car to the Comparison tab (a Comparison row for the same car wins outright).

The tab is typed by hand, so small slips are read as they were meant (a tab named "Add car", a "Make" column,
"hatchback" in small letters). What can't be read is told in the missing-data issue: no car is skipped silently.
"""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
import sitedata as S

TAB = 'Add a car'
ROWS = 'data/added-rows.json'
LOOKUPS = 'data/added-cars.json'
# The tab's own columns. Any other column named like a Comparison column overrides that column.
KEYS = ['Brand', 'Model', 'Year', 'Trim', 'Body style']
NEEDED = ['Brand', 'Model', 'Year']
# Other words for them, as headings.
ALSO = {'make': 'Brand', 'body': 'Body style', 'bodytype': 'Body style'}
# Worked out by the site, never looked up (where the inputs are there). The page itself works out Est. miles, from today's
# date: written into data.js it would differ from one build to the next.
DERIVED = ['Est. miles', '5-year cost $', 'Annual fuel $', 'Reliability (High/Med/Low)', 'Safety level (High/Med/Low)',
    'HP per 1,000 lb', 'Power level']
# Given by the person on the Add a car tab, not looked up.
GIVEN = ['CR reliability (0-100)', 'CR owner satisfaction (0-100)', 'Summary', 'Top pick']
# Cells a lookup must have before the car goes on the site.
READY = ['KBB private party $', 'Description', 'Size', 'Gas/Hybrid', 'Combined MPG']


def low(v):
    return re.sub(r'\s+', ' ', str(v if v is not None else '').strip().lower())


def key(brand, model, year, trim):
    y = S.num(year)
    return (low(brand), low(model), str(int(y)) if y else low(year), low(trim))


def find_tab(sheets):
    """The Add a car tab, also when its name is a little off ("Add car", "Add a new car", "add-a-car-tab"); None without one."""
    near = lambda t: re.fullmatch(r'add(ed)?(a|the)?(new)?cars?(tab|sheet)?', re.sub(r'[^a-z]', '', t.lower()))
    return next((ws for ws in sheets if low(ws.title) == TAB.lower()), None) or next((ws for ws in sheets if near(ws.title)), None)


def headings(cells, extra=()):
    """The tab's headings under the names the site uses: 'body style', 'Make' and 'CR reliability' are 'Body style', 'Brand'
    and 'CR reliability (0-100)'. None for an empty heading and for one that starts with #."""
    cells = [str(c).strip() if c is not None else '' for c in cells]
    if cells and '|' in cells[0] and not any(cells[1:]):  # every name pasted into the first cell
        cells = [c.strip() for c in cells[0].split('|')]
    plain = lambda h: re.sub(r'[^a-z0-9]', '', re.sub(r'\([^)]*\)', '', h.lower()))
    names = {**ALSO, **{plain(k): k for k in [*S.COLUMNS, S.TRIM, *KEYS, *extra]}}
    return [None if not c or c.startswith('#') else names.get(plain(c), c) for c in S.header(cells)]


def body_style(v):
    """A typed body style as the site spells it: 'hatchback', '4-door sedan' and 'SUV' are 'Hatchback', 'Sedan' and 'SUV'."""
    has = [name for word, name in (('sedan', 'Sedan'), ('hatch', 'Hatchback'), ('convertible', 'Convertible'), ('suv', 'SUV'),
                                   ('wagon', 'Wagon')) if word in low(v)]
    return 'Sedan or hatchback' if has == ['Sedan', 'Hatchback'] else has[0] if len(has) == 1 else v


def read_tab(ws, extra=()):
    """The Add a car tab as ({row number: {column: value}}, [what is wrong with the tab itself]). extra = the columns
    people added to the Comparison tab, which count here too."""
    clean = lambda v: (v.strip() or None) if isinstance(v, str) else v.isoformat() if hasattr(v, 'isoformat') else v
    it = ws.iter_rows(values_only=True)
    head = headings(next(it, []), extra)
    known = {*S.COLUMNS, S.TRIM, *KEYS, *extra}
    typed = [(n, [clean(v) for v in r]) for n, r in enumerate(it, start=2)]
    typed = [(n, r) for n, r in typed if any(v is not None for v in r)]
    lack = [k for k in NEEDED if k not in head]
    if lack:
        # a tab still being set up says nothing; one with a car on it does (a row below, or a car where the names belong)
        if not typed and (known & set(head) or sum(h is not None for h in head) < 3): return {}, []
        return {}, [f'row 1 must hold the column names, one per cell: {", ".join(KEYS)}. {", ".join(lack)} '
                    f'{"is" if len(lack) == 1 else "are"} missing, so no car on this tab was read']
    out, unused = {}, []
    for n, r in typed:
        row = {h: v for h, v in zip(head, r) if h and v is not None}
        unused += [h for h in row if h not in known and h not in unused]
        if low(row.get('Brand')) == 'vw': row['Brand'] = 'Volkswagen'
        if 'Body style' in row: row['Body style'] = body_style(row['Body style'])
        if S.PICK in row: row[S.PICK] = 'Yes' if low(row[S.PICK]) in ('yes', 'y', 'true', 'x', '1') else None  # true = a ticked checkbox
        if any(k in row for k in KEYS): out[str(n)] = row
    return out, [f'the site has no "{h}" column, so what is typed in it is not used. Give it the name of a Comparison '
                 'column, or put # before its name if it is not meant for the site' for h in unused]


def load(path, empty):
    return json.load(open(path, encoding='utf-8')) if os.path.exists(path) else empty


# ---- what the site works out ----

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


def derive(x):
    """The cells the site works out, from a row's other cells. Leaves out what it can't work out."""
    out = {}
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

def on_comparison(x, trim, comparison):
    """Whether the Comparison tab already has this car: same brand, year and body style, same model and trim. That tab writes
    the trim in the model's name ("Golf SE"), the site trim label or the priced trim ("LX, 4-door sedan"). Another trim
    of a car that is there is a car of its own."""
    words = lambda *v: set(re.findall(r'[a-z0-9.]+', ' '.join(low(t) for t in v))) - {'or'}
    for _, y in comparison:
        if low(x.get('Brand')) != low(y.get('Brand')) or S.num(x.get('Year')) != S.num(y.get('Year')): continue
        if words(x.get('Body style')) and not words(x.get('Body style')) & words(y.get('Body style')): continue
        trims = words(y.get(S.TRIM), str(y.get('Priced trim') or '').split(',')[0])
        if low(x.get('Model')) == low(y.get('Model')) and (S.blank(trim) or not trims): return True
        if not S.blank(trim) and words(x.get('Model'), trim) <= words(y.get('Model')) | trims: return True
    return False


def lookup_for(t, entries):
    """The looked-up values for a row of the tab. A sedan and a hatchback of one trim have their own, told apart by "body"."""
    same = [e for e in entries if key(e.get('brand'), e.get('model'), e.get('year'), e.get('trim'))
            == key(t.get('Brand'), t.get('Model'), t.get('Year'), t.get('Trim'))]
    b = low(t.get('Body style'))
    return next((e for e in same if low(e.get('body')) == b), None) or next((e for e in same if not b or not e.get('body')), None)


def merge(tab_rows, lookups, cards, comparison):
    """Returns (rows, problems, extra_cards):
    rows = [(tab row number, row)] ready for the site, each row marked with _tab;
    problems = [(tab row number, row, reason)] for rows not on the site yet;
    extra_cards = the lookup cards those rows need that the Cards tab doesn't have."""
    lcards = {c['id']: c for c in lookups.get('cards', []) if c.get('id')}
    tab_ids = {c['id'] for c in cards}
    rows, problems, extra, first = [], [], {}, {}
    for n in sorted(tab_rows, key=int):
        t = tab_rows[n]
        n = int(n)
        miss = [k for k in NEEDED if S.blank(t.get(k))]
        if miss:
            problems.append((n, dict(t, _tab=TAB), 'not on the site: ' + ', '.join(miss) + (' is' if len(miss) == 1 else ' are') + ' empty'))
            continue
        y = S.num(t['Year'])
        if y is None or y != int(y) or not 1980 <= y <= 2100:
            problems.append((n, dict(t, _tab=TAB), 'not on the site: Year must be one model year, such as 2016. For several years, add one row for each'))
            continue
        k = key(t['Brand'], t['Model'], y, t.get('Trim')) + (low(t.get('Body style')),)
        if k in first:
            problems.append((n, dict(t, _tab=TAB), f'the same car is on row {first[k]}: delete one of the two rows'))
            continue
        first[k] = n
        e = lookup_for(t, lookups.get('cars', []))
        looked = dict(e.get('values') or {}) if e else {}
        given = {k: v for k, v in t.items() if k != 'Trim'}
        # the name beside the year on the site: the typed trim, unless the lookup gives a clearer label
        if S.blank(t.get(S.TRIM)) and S.blank(looked.get(S.TRIM)) and not S.blank(t.get('Trim')): given[S.TRIM] = t['Trim']
        base = dict(looked); base.update(given)
        x = dict(looked); x.update(derive(base)); x.update(given)
        x['_tab'] = TAB
        if on_comparison(x, t.get('Trim'), comparison):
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
    # a sedan and a hatchback of one trim would show under the same name: add the body style to both
    name = lambda x: (x.get('_card') or (low(x['Brand']), low(x['Model'])), S.num(x['Year']), low(x.get(S.TRIM)))
    names = [name(x) for _, x in rows]
    for (_, x), k in zip(rows, names):
        if names.count(k) > 1: x[S.TRIM] = ' '.join(str(v) for v in (x.get(S.TRIM), x.get('Body style')) if not S.blank(v))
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
        t = tab[str(n)]
        print(f'\nrow {n}: {S.label(t)} {t.get("Trim") or ""} ({t.get("Body style") or "no body style"}): {why}')
        if why.startswith('waiting'):
            print(json.dumps({'brand': t['Brand'], 'model': t['Model'], 'year': int(S.num(t['Year'])),
                'trim': t.get('Trim'), 'body': t.get('Body style'), 'card': '', 'values': {k: None for k in S.COLUMNS + ['Priced trim', 'Priced miles']
                if k not in DERIVED and k not in GIVEN and k not in x}}, indent=1))


if __name__ == '__main__':
    main()
