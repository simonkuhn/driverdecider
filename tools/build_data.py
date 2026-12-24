"""Write site/data.js from data/sheet-rows.json (Comparison tab), data/cards.json (Cards tab) and the cars added on
the Add a car tab (data/added-rows.json, filled in from data/added-cars.json: see added_cars.py).

Photos are not touched here: import_sheet.py downloads and resizes them into site/img and records the files
in data/cards.json. Rows that can't go on the site are printed and left out.
"""
import json, os, sys
sys.path.insert(0, os.path.dirname(__file__))
import sitedata as S
import added_cars as A

OUT = 'site/data.js'


def build(quiet=False):
    head, rows = S.load_rows()
    cards = S.load_cards()
    # cars from the sheet's Add a car tab, filled in from data/added-cars.json (their cards are in cards.json already)
    added, waiting, _ = A.merge(A.load(A.ROWS, {}), A.load(A.LOOKUPS, {}), [c for c in cards if not c.get('added')], rows)
    groups, problems = S.group(cards, rows + added)
    problems = waiting + problems
    extra = S.extras(head)
    out = [S.site_card(c, rs, extra) for c, rs in groups]
    js = 'window.CARS=' + json.dumps(out, ensure_ascii=False, separators=(',', ':')) + ';\n'
    if extra: js += 'window.CARS_EXTRA=' + json.dumps(extra, ensure_ascii=False) + ';\n'
    old = open(OUT, encoding='utf-8').read() if os.path.exists(OUT) else ''
    if js != old: open(OUT, 'w', encoding='utf-8').write(js)
    if not quiet:
        print(len(out), 'cards,', sum(len(g['rows']) for g in out), 'rows', '(changed)' if js != old else '(unchanged)')
        for n, x, why in problems: print(f'row {n} ({S.label(x)}): {why}')
    return groups, problems, js != old


if __name__ == '__main__':
    build()
