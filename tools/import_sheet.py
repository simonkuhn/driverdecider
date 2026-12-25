"""Bring the site up to date with the Google Sheet.

    python3 tools/import_sheet.py sheet.xlsx

sheet.xlsx is the Google Sheet downloaded as Excel (the workflow fetches it from the sheet's link). It needs a
"Comparison" tab (one row per model year, header in row 1) and a "Cards" tab (one row per card on the site).

What it does:
1. Checks the sheet. If something structural is wrong (a tab or column missing, far fewer rows than before) it
   stops with exit code 2 and changes nothing, so the site stays as it is. The reason goes in import-error.txt.
2. Writes data/sheet-rows.json, data/cards.json and data/added-rows.json (the optional "Add a car" tab: see
   added_cars.py; the cards its cars need come from data/added-cars.json and are added to cards.json).
3. Downloads any photo whose link changed, resizes it into site/img, and removes photos no card uses any more.
4. Rebuilds site/data.js (build_data.py) and writes the missing-data list to data/gaps.json.

Rows with a problem (no price, no matching card...) are left off the site and listed in data/gaps.json;
the rest of the sheet still goes live.
"""
import io, json, os, re, sys, urllib.parse, urllib.request
sys.path.insert(0, os.path.dirname(__file__))
import sitedata as S
import added_cars as A
import build_data

IMG = 'site/img/'
GAPS = 'data/gaps.json'
KNOWN = 'data/known-gaps.json'
UA = 'DriverDecider-site-build/1.0 (photo copy for a static site)'
PLACEHOLDER = 'img/placeholder_ext.jpg', 'img/placeholder_card.jpg', 'img/placeholder_int.jpg'


class Stop(Exception):
    pass


def tab(wb, name):
    for ws in wb.worksheets:
        if ws.title.strip().lower() == name.lower(): return ws
    raise Stop(f'The sheet has no "{name}" tab.')


def cell(v):
    if isinstance(v, str):
        v = v.strip()
        return v or None
    if hasattr(v, 'isoformat'): return v.isoformat()
    return v


def read_comparison(ws):
    it = ws.iter_rows(values_only=True)
    head = S.header([cell(h) for h in next(it, [])])
    missing = [c for c in S.COLUMNS if c not in head]
    if missing:
        said = [c + (f' (the sheet has "{S.near(c, head)}": rename it to "{c}")' if S.near(c, head) else '') for c in missing]
        raise Stop('The Comparison tab is missing these columns (renamed or deleted?): ' + ', '.join(said))
    # '#' columns are never copied: they stay in the sheet only
    cols = S.COLUMNS + ([S.TRIM] if S.TRIM in head else []) + S.extras(head)
    dup = sorted({h for h in cols if cols.count(h) > 1})
    if dup: raise Stop('The Comparison tab has two columns named ' + ', '.join(dup) + '.')
    idx = [head.index(c) for c in cols]
    out = {'1': cols}
    for n, r in enumerate(it, start=2):
        vals = [cell(r[i]) if i < len(r) else None for i in idx]
        if all(v is None for v in vals): continue
        out[str(n)] = vals
    return out


def read_cards(ws):
    it = ws.iter_rows(values_only=True)
    head = [cell(h) for h in next(it, [])]
    names = [h for h, _ in S.CARD_COLUMNS]
    plain = {h.rstrip('*'): k for h, k in S.CARD_COLUMNS}
    have = {(h or '').rstrip('*').strip(): i for i, h in enumerate(head)}
    missing = [h.rstrip('*') for h in names if h.endswith('*') and h.rstrip('*') not in have]
    if missing: raise Stop('The Cards tab is missing these columns: ' + ', '.join(missing))
    cards, seen = [], set()
    for n, r in enumerate(it, start=2):
        c = {}
        for h, k in plain.items():
            v = cell(r[have[h]]) if h in have and have[h] < len(r) else None
            c[k] = '' if v is None else (str(int(v)) if isinstance(v, float) and v.is_integer() else str(v) if not isinstance(v, bool) else v)
        if not c['id']: continue
        need = [h.rstrip('*') for h, k in S.CARD_COLUMNS if h.endswith('*') and not c[k]]
        if need: raise Stop(f'Cards tab row {n} ({c["id"]}) has empty: ' + ', '.join(need))
        if c['id'] in seen: raise Stop(f'Cards tab: card id "{c["id"]}" is used twice.')
        if not re.fullmatch(r'[a-z0-9-]+', c['id']): raise Stop(f'Cards tab row {n}: card id "{c["id"]}" should be lowercase letters and digits only.')
        seen.add(c['id'])
        c['contain'] = str(c['contain']).strip().lower() in ('yes', 'true', 'y', '1')
        c['csYears'] = [int(y) for y in re.findall(r'\d{4}', str(c['csYears']))]
        cards.append(c)
    if not cards: raise Stop('The Cards tab has no cards.')
    return cards


# ---- photos ----

def direct(url):
    """Turn a share link into a link to the image itself."""
    u = url.strip()
    m = re.match(r'https?://commons\.wikimedia\.org/wiki/(File:.+)$', u)
    if m: return 'https://commons.wikimedia.org/wiki/Special:FilePath/' + urllib.parse.quote(urllib.parse.unquote(m.group(1)[5:])) + '?width=1600'
    m = re.search(r'drive\.google\.com/(?:file/d/|open\?id=|uc\?(?:.*&)?id=)([\w-]+)', u)
    if m: return f'https://drive.google.com/uc?export=download&id={m.group(1)}'
    if 'dropbox.com' in u: return re.sub(r'([?&])dl=0', r'\1dl=1', u) if 'dl=0' in u else u + ('&' if '?' in u else '?') + 'dl=1'
    return u


def fetch(url):
    from PIL import Image, ImageOps
    if not re.match(r'https?://', url): raise ValueError('the photo link must start with https://')
    req = urllib.request.Request(direct(url), headers={'User-Agent': UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        data = r.read(30_000_001)
    if len(data) > 30_000_000: raise ValueError('the photo is over 30 MB')
    try:
        im = Image.open(io.BytesIO(data)); im.load()
    except Exception:
        raise ValueError('the photo link does not lead to an image file (for Google Drive, share it as "Anyone with the link")')
    return ImageOps.exif_transpose(im).convert('RGB')


def save(im, path, w, q):
    im = im.copy(); im.thumbnail((w, w * 2))
    im.save('site/' + path, quality=q, optimize=True, progressive=True)


def tone(im):
    px = list(im.resize((60, 40)).getdata()); px.sort(key=lambda p: -(max(p) - min(p)))
    top = px[:400]; c = [sum(p[i] for p in top) // len(top) for i in range(3)]
    return '#%02x%02x%02x' % tuple(int(v * 0.32 + 12) for v in c)


def placeholder():
    from PIL import Image
    if all(os.path.exists('site/' + p) for p in PLACEHOLDER): return
    im = Image.new('RGB', (900, 600), (58, 62, 66))
    save(im, PLACEHOLDER[0], 900, 80); save(im, PLACEHOLDER[1], 680, 72); save(im, PLACEHOLDER[2], 900, 80)


def photos(cards, old):
    for c in cards:
        p = old.get(c['id'], {})
        c['placeholder'], c['photoErrors'] = [], []
        for kind, word in (('ext', 'outside'), ('int', 'inside')):
            url, src, f = c[kind + 'Url'], p.get(kind + 'Src', ''), p.get(kind + 'File')
            if f and not os.path.exists('site/' + f): f = None
            c[kind + 'Src'] = src
            if kind == 'ext':
                c['cardFile'], c['tone'] = (p.get('cardFile'), p.get('tone')) if f else (None, None)
            if url and (url != src or not f):
                try:
                    im = fetch(url)
                    f = f'img/{c["id"]}_{kind}.jpg'
                    save(im, f, 900, 80)
                    if kind == 'ext':
                        c['cardFile'] = f'img/{c["id"]}_card.jpg'; save(im, c['cardFile'], 680, 72); c['tone'] = tone(im)
                    c[kind + 'Src'] = url
                    print(f'{c["id"]}: new {word} photo from {url}')
                except Exception as e:
                    c['photoErrors'].append(f'{word} photo could not be copied ({e}); ' + ('the old photo stays' if f else 'showing a blank photo'))
            if not f:
                placeholder(); f = PLACEHOLDER[0 if kind == 'ext' else 2]
                if kind == 'ext': c['cardFile'] = PLACEHOLDER[1]
                c['placeholder'].append(word)
            c[kind + 'File'] = f
    used = {c[k] for c in cards for k in ('extFile', 'cardFile', 'intFile')}
    for name in os.listdir(IMG):
        if name.endswith('.jpg') and 'img/' + name not in used: os.remove(IMG + name)


def main(path):
    from openpyxl import load_workbook
    try:
        wb = load_workbook(path, data_only=True, read_only=True)
    except Exception:
        raise Stop('Google sent something that is not a spreadsheet. Is the sheet shared as "Anyone with the link: Viewer"?')
    rows = read_comparison(tab(wb, 'Comparison'))
    cards = read_cards(tab(wb, 'Cards'))
    ws = A.find_tab(wb.worksheets)  # the Add a car tab is optional
    added, notes = A.read_tab(ws, S.extras(rows['1'])) if ws is not None else ({}, [])
    print('Add a car tab:', 'not in the sheet' if ws is None else f'{len(added)} cars')
    # make sure a broken sheet can't empty the site
    if os.path.exists(S.ROWS):
        before = len(json.load(open(S.ROWS))) - 1
        if len(rows) - 1 < max(10, before // 2):
            raise Stop(f'The Comparison tab has {len(rows) - 1} rows, the site has {before}. That looks like a mistake, so nothing was changed.')
    old = {c['id']: c for c in S.load_cards()} if os.path.exists(S.CARDS) else {}
    comparison = [(int(k), S.read_row(rows['1'], v)) for k, v in rows.items() if k != '1']
    trial, probs = S.group(cards, comparison)
    if len(trial) == 0: raise Stop('No row of the Comparison tab matches a card, so nothing was changed.')
    # cards for added cars come from data/added-cars.json; they get their photos like the Cards tab's
    _, _, extra = A.merge(added, A.load(A.LOOKUPS, {}), cards, comparison)
    cards += [A.card_entry(c) for c in extra if c['id'] not in {x['id'] for x in cards}]
    photos(cards, old)
    json.dump(rows, open(S.ROWS, 'w'), indent=0, ensure_ascii=False)
    json.dump(added, open(A.ROWS, 'w'), indent=1, ensure_ascii=False)
    keep = [k for _, k in S.CARD_COLUMNS] + ['added', 'extSrc', 'intSrc', 'extFile', 'cardFile', 'intFile', 'tone', 'placeholder', 'photoErrors']
    json.dump([{k: c.get(k) for k in keep} for c in cards], open(S.CARDS, 'w'), indent=1, ensure_ascii=False)
    groups, problems, changed = build_data.build()
    write_gaps(groups, problems, notes)


def write_gaps(groups, problems, notes=()):
    """data/gaps.json: what is missing, one line each. notes = what is wrong with the Add a car tab as a whole."""
    known = json.load(open(KNOWN)) if os.path.exists(KNOWN) else []
    out = [dict(car=f'{A.TAB} tab', what=note) for note in notes]
    for g in S.gaps(groups, problems):
        if 'cells' in g:
            g['cells'] = [k for k in g['cells'] if not any(x['car'] == g['car'] and x['cell'] == k for x in known)]
            if not g['cells']: continue
            g['what'] = 'empty: ' + ', '.join(g['cells'])
        out.append(g)
    json.dump(out, open(GAPS, 'w'), indent=1, ensure_ascii=False)
    print(len(out), 'lines of missing data')


if __name__ == '__main__':
    try:
        main(sys.argv[1])
    except Stop as e:
        print('NOT UPDATED:', e)
        open('import-error.txt', 'w').write(str(e))
        sys.exit(2)
    except Exception as e:  # something these tools don't expect: the run fails, and the issue says the change is not on the site
        open('import-error.txt', 'w').write(f'The update stopped on an error in its own code ({type(e).__name__}: {e}).')
        raise
