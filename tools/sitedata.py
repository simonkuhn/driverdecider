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
        hit = [g for g in groups if matches(g[0], x)]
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


def gaps(groups, problems):
    """Missing data, one line per row and per card."""
    out = []
    for n, x, why in problems:
        out.append(dict(row=n, car=label(x), what=why))
    for card, rs in groups:
        if card.get('placeholder'):
            out.append(dict(card=card['id'], car=card['brand'] + ' ' + card['title'] + ', ' + card['gen'],
                what='no photo yet: ' + ', '.join(card['placeholder'])))
        for msg in card.get('photoErrors') or []:
            out.append(dict(card=card['id'], car=card['brand'] + ' ' + card['title'] + ', ' + card['gen'], what=msg))
        for n, x in rs:
            miss = [k for k in WATCHED if blank(x.get(k))]
            if miss: out.append(dict(row=n, car=label(x), what='empty: ' + ', '.join(miss), cells=miss))
    return out


def label(x):
    y = num(x.get('Year'))
    return ' '.join(s for s in [str(int(y)) if y else str(x.get('Year') or ''), str(x.get('Brand') or ''), str(x.get('Model') or '')] if s).strip()
