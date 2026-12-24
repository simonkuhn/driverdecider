"""Shared rules for turning the sheet's rows and cards into the site's data.

Used by build_data.py (writes site/data.js) and import_sheet.py (reads the Google Sheet).

- data/sheet-rows.json: the Comparison tab, {row number: [cells]}, row "1" is the header.
- data/cards.json: one entry per card on the site (a car generation), from the Cards tab, plus the photo
  files the build made for it.
"""
import json, re

ROWS = 'data/sheet-rows.json'
CARDS = 'data/cards.json'

# Columns the page reads, in sheet order. Other columns in the sheet are left off the site.
COLUMNS = ["Brand", "Model", "Year", "Est. miles", "Description", "Size", "Body style", "KBB private party $", "5-year cost $",
    "Gas/Hybrid", "NHTSA stars", "IIHS award", "Serious recalls", "Combined MPG", "Annual fuel $", "Reliability (High/Med/Low)",
    "CR reliability (0-100)", "CR owner satisfaction (0-100)", "Safety level (High/Med/Low)", "Annual repair cost $",
    "Annual maintenance $", "Annual insurance $", "Bluetooth", "Backup camera", "Cruise control", "Heated seats", "Keyless entry",
    "Push-button start", "USB/aux input", "Cargo (cu ft)", "Rear legroom (in)", "Turning circle (ft)", "Number for sale (Autotrader)",
    "Notes", "CR best used pick", "Summary", "Horsepower", "Curb weight (lb)", "HP per 1,000 lb", "Interior quality", "Power level",
    "Top pick", "Engine", "Transmission", "Drive"]
# Optional Comparison column: the version name shown on the site (otherwise worked out from the model name).
TRIM = "Site trim label"


PICK = "Top pick"


def header(head):
    """The Comparison header with the pick column under its current name. The column was once named after
    its owner ("<name>'s pick"); a sheet that still has that header keeps working, and so does a header typed
    a little differently (Top Pick, Top picks, Top-pick)."""
    old = lambda h: isinstance(h, str) and re.fullmatch(r"\S+['’]s picks?", h.strip(), re.I)
    new = lambda h: isinstance(h, str) and re.sub(r'[^a-z]', '', h.lower()) in ('toppick', 'toppicks')
    if any(new(h) for h in head):  # the renamed column is there: an old one left beside it stays off the site
        return [PICK if new(h) else '#' + h if old(h) else h for h in head]
    return [PICK if old(h) else h for h in head]


def near(name, head):
    """A header in the sheet that looks like a missing column's name, to say so in the error."""
    import difflib
    have = [h for h in head if isinstance(h, str) and h not in S_KNOWN]
    key = lambda t: re.sub(r'[^a-z0-9]', '', t.lower())
    hit = [h for h in have if key(h) == key(name)] or difflib.get_close_matches(name, have, n=1, cutoff=0.6)
    if not hit and name == PICK: hit = [h for h in have if 'pick' in h.lower()][:1]
    return hit[0] if hit else None


def extras(head):
    """Columns someone added to the Comparison tab: shown on each car's detail view under 'More about this car'.
    A column whose name starts with # stays off the site."""
    return [h for h in head if h and h not in S_KNOWN and not str(h).startswith('#')]

S_KNOWN = set(COLUMNS) | {TRIM}

# Cards tab: header -> key in data/cards.json. Required ones are marked with *.
CARD_COLUMNS = [
    ("Card id*", "id"), ("Brand*", "brand"), ("Model*", "match"), ("Description starts with", "desc"), ("Body style", "body"),
    ("Title*", "title"), ("Generation*", "gen"),
    ("Exterior photo link", "extUrl"), ("Interior photo link", "intUrl"),
    ("Exterior photo credit", "credExt"), ("Interior photo credit", "credInt"), ("Show whole photo", "contain"),
    ("Make (link slug)*", "make"), ("Model (link slug)*", "model"), ("KBB model slug", "kbbModel"), ("IIHS slug", "iihs"),
    ("NHTSA model", "nhtsaModel"), ("CR model slug", "crModel"), ("CarGurus id", "cg"),
    ("Carsurvey slug", "csSlug"), ("Carsurvey years", "csYears"),
]

# Cells that must be filled for a row to be on the site at all.
NEEDED = ["Brand", "Model", "Year", "Description", "Body style", "KBB private party $", "5-year cost $"]
# Cells reported as missing data when blank ("NA" counts as filled: it means the source has no figure).
WATCHED = ["KBB private party $", "Annual repair cost $", "Annual insurance $", "CR reliability (0-100)",
    "CR owner satisfaction (0-100)", "NHTSA stars", "IIHS award", "Combined MPG", "Number for sale (Autotrader)",
    "Horsepower", "Curb weight (lb)", "Reliability (High/Med/Low)", "Safety level (High/Med/Low)", "Summary",
    "Engine", "Transmission", "Drive"]
# Also reported when blank, except on a row priced at a seller's asking price (its Notes say "asking price"):
# what KBB's price is for. Without "Priced miles" the page silently falls back to 12,000 miles a year.
WATCHED_KBB = ["Priced trim", "Priced miles"]


def blank(v):
    return v is None or (isinstance(v, str) and not v.strip())


def num(v):
    if isinstance(v, bool): return None
    if isinstance(v, (int, float)): return v
    if isinstance(v, str):
        s = v.strip().replace('$', '').replace(',', '')
        try: return float(s)
        except ValueError: return None
    return None


def clean(v):
    if isinstance(v, float) and v.is_integer(): return int(v)
    if isinstance(v, str): return v.strip() or None
    return v


def load_rows(path=ROWS):
    r = json.load(open(path))
    head = header(r['1'])
    return head, [(int(k), dict(zip(head, r[k]))) for k in sorted(r, key=int) if k != '1']


def load_cards(path=CARDS):
    return json.load(open(path))


def matches(card, x):
    if (x.get('Brand') or '').strip().lower() != card['brand'].strip().lower(): return False
    m, model = card['match'].strip(), (x.get('Model') or '').strip()
    if m.endswith('*'):
        if not model.lower().startswith(m[:-1].strip().lower()): return False
    elif model.lower() != m.lower(): return False
    if card.get('desc') and not (x.get('Description') or '').startswith(card['desc']): return False
    if card.get('body') and (x.get('Body style') or '') != card['body']: return False
    return True


def variant(card, x, bodies):
    """The version name shown beside the year, such as '2.5', 'SE' or 'Hatchback'."""
    if not blank(x.get(TRIM)): return str(x[TRIM]).strip()
    t = ''
    m = card['match'].strip()
    if m.endswith('*'): t = (x.get('Model') or '')[len(m) - 1:].strip()
    if TRIM in x: return t  # the sheet has the label column: blank means no label beyond the model name
    # Older copies of the sheet without the label column
    d = x.get('Description') or ''
    if '2-door' in d and len(bodies) == 1 and card['id'] == 'golf':
        t = (t + ' ' if t else '') + ('Launch Edition 2-door' if 'Launch' in d else 'Base 2-door')
    if len(bodies) > 1 and x.get('Body style') != 'Sedan or hatchback': t = x['Body style']
    if card['id'] == 'x1': t = 'xDrive35i M Sport'
    return t


def group(cards, rows):
    """Put each row on its card. Returns (groups, problems): groups = [(card, [(rownum, row)])];
    problems = [(rownum, row, reason)] for rows left off the site."""
    groups = [(c, []) for c in cards]
    problems = []
    for n, x in rows:
        if all(blank(v) for v in x.values()): continue
        miss = [k for k in NEEDED if blank(x.get(k))]
        if miss:
            problems.append((n, x, 'left off the site: ' + ', '.join(miss) + (' is' if len(miss) == 1 else ' are') + ' empty')); continue
        bad = [k for k in ("Year", "KBB private party $", "5-year cost $") if num(x[k]) is None]
        if bad:
            problems.append((n, x, 'left off the site: ' + ', '.join(bad) + ' must be a number')); continue
        # a car from the Add a car tab whose lookup names its card goes on that card
        hit = [g for g in groups if g[0]['id'] == x['_card']] if x.get('_card') else [g for g in groups if matches(g[0], x)]
        if not hit:
            problems.append((n, x, 'left off the site: no card on the Cards tab matches its brand, model and description')); continue
        if len(hit) > 1:
            problems.append((n, x, 'left off the site: more than one card matches it (' + ', '.join(g[0]['id'] for g in hit) + ')')); continue
        hit[0][1].append((n, x))
    return [(c, rs) for c, rs in groups if rs], problems


def site_rows(card, rs, extra=()):
    rs = sorted(rs, key=lambda t: (num(t[1]['Year']), num(t[1]['KBB private party $'])))
    bodies = {x.get('Body style') for _, x in rs}
    items = []
    for _, x in rs:
        d = {k: clean(x.get(k)) for k in list(COLUMNS) + list(extra)}
        d['Year'] = int(num(x['Year']))
        d['variant'] = variant(card, x, bodies)
        notes = x.get('Notes') or ''
        # a specific car: the price is its asking price and Est. miles its odometer (Notes say so)
        if 'asking price' in notes:
            d['asking'] = True
            # KBB ranges written in Notes as 'Very Good $6,265-$7,690, Excellent $6,515-$8,015'
            d['kbbRanges'] = [[c, int(lo.replace(',', '')), int(hi.replace(',', ''))] for c, lo, hi in
                re.findall(r'(Excellent|Very Good|Good|Fair) \$([\d,]+)-\$([\d,]+)', notes)]
        items.append(d)
    return items


def site_card(card, rs, extra=()):
    yrs = card.get('csYears') or []
    return dict(id=card['id'], title=card['title'], brand=card['brand'], gen=card['gen'],
        ext=card['extFile'], card=card['cardFile'], int=card['intFile'], tone=card.get('tone') or '#2a2f33',
        contain=bool(card.get('contain')), credExt=card.get('credExt') or '', credInt=card.get('credInt') or '',
        make=card['make'], model=card['model'], kbbModel=card.get('kbbModel') or card['model'], iihs=card.get('iihs') or None,
        nhtsa=card.get('nhtsaModel') or '', crModel=card.get('crModel') or card['model'], cg=card.get('cg') or '',
        cs=[card['csSlug'], yrs] if card.get('csSlug') else None, rows=site_rows(card, rs, extra))


# The page works the 5-year cost breakdown out again from these (COST_PARTS and costTip in web/page.html):
# sales tax, yearly license fee, years, the factor added to repairs for an older car, miles a year, fuel prices.
TAX, VLF, YEARS, REPAIR_X, MILES = 0.08625, 0.0065, 5, 1.3, 12000
FUEL_PRICE = {'premium': 6.15, 'regular': 5.75}


def cost_drift(groups):
    """Rows whose 5-year cost or yearly fuel cost no longer follows from the figures above, which the page shows
    in each car's cost breakdown. One line when the sheet's assumptions have changed, so the page can be brought in step."""
    cost, fuel, n = [], [], 0
    for card, rs in groups:
        for _, x in rs:
            p, tot = num(x.get('KBB private party $')), num(x.get('5-year cost $'))
            f, mpg = num(x.get('Annual fuel $')), num(x.get('Combined MPG'))
            if p is None or tot is None: continue
            n += 1
            want = p * (1 + TAX + YEARS * VLF) + YEARS * (f or 0) + YEARS * REPAIR_X * ((num(x.get('Annual repair cost $')) or 0) + (num(x.get('Annual maintenance $')) or 0))
            if abs(want - tot) > 2: cost.append(label(x))
            if f and mpg:
                price = FUEL_PRICE['premium' if 'premium' in str(x.get('Gas/Hybrid') or '') else 'regular']
                if abs(MILES / mpg * price - f) > 2: fuel.append(label(x))
    out = []
    for bad, what, where in ((cost, '5-year cost', 'the tax, license fee or repair factor'), (fuel, 'yearly fuel cost', 'the miles a year or fuel price')):
        if not bad: continue
        some = ', '.join(bad[:3]) + (f' and {len(bad) - 3} more' if len(bad) > 3 else '')
        out.append(dict(car='Cost breakdown', what=f'the {what} of {len(bad)} of {n} rows ({some}) does not match the figures the page explains it with. '
            f'If {where} changed in the sheet, update the same figures in web/page.html (COST_PARTS, costTip) and tools/sitedata.py'))
    return out


def gen_mismatch(card, x):
    """A row that says '5th gen' on a card titled '6th generation': it would show under the wrong generation and photo."""
    a = re.match(r'(\d+(?:st|nd|rd|th)) gen', str(x.get('Description') or ''))
    b = re.match(r'(\d+(?:st|nd|rd|th)) gen', str(card.get('gen') or ''))
    if a and b and a.group(1) != b.group(1):
        return f'its description says {a.group(1)} gen but it is on the {card["title"]} card for the {b.group(1)} generation (add a card, or fill "Description starts with" on the Cards tab)'


def gaps(groups, problems):
    """Missing data, one line per row and per card."""
    out = []
    for n, x, why in problems:
        out.append(dict(row=n, car=label(x), what=why, **where(x)))
    # a whole column gone is one line, not one per row
    have = {k for _, rs in groups for _, x in rs for k in x}
    for k in WATCHED_KBB:
        if k not in have:
            out.append(dict(car='Comparison tab', what=f'the "{k}" column is missing' +
                (', so Est. miles falls back to 12,000 miles a year' if k == 'Priced miles' else '')))
    for card, rs in groups:
        if card.get('placeholder'):
            out.append(dict(card=card['id'], car=card['brand'] + ' ' + card['title'] + ', ' + card['gen'],
                what='no photo yet: ' + ', '.join(card['placeholder'])))
        for msg in card.get('photoErrors') or []:
            out.append(dict(card=card['id'], car=card['brand'] + ' ' + card['title'] + ', ' + card['gen'], what=msg))
        for n, x in rs:
            miss = [k for k in WATCHED if blank(x.get(k))]
            if 'asking price' not in str(x.get('Notes') or ''):
                miss += [k for k in WATCHED_KBB if k in have and blank(x.get(k))]
            if miss: out.append(dict(row=n, car=label(x), what='empty: ' + ', '.join(miss), cells=miss, **where(x)))
            wrong = gen_mismatch(card, x)
            if wrong: out.append(dict(row=n, car=label(x), what=wrong, **where(x)))
    return out + cost_drift(groups)


def where(x):
    """Rows from the Add a car tab say so in the missing-data list (row numbers are that tab's)."""
    return {'tab': x['_tab']} if x.get('_tab') else {}


def label(x):
    y = num(x.get('Year'))
    return ' '.join(s for s in [str(int(y)) if y else str(x.get('Year') or ''), str(x.get('Brand') or ''), str(x.get('Model') or '')] if s).strip()
