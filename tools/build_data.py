"""Write site/data.js from data/sheet-rows.json (Comparison tab) and data/cards.json (Cards tab).

Photos are not touched here: import_sheet.py downloads and resizes them into site/img and records the files
in data/cards.json. Rows that can't go on the site are printed and left out.
"""
import json, os, sys
sys.path.insert(0, os.path.dirname(__file__))
import sitedata as S

OUT = 'site/data.js'


def build(quiet=False):
    head, rows = S.load_rows()
    cards = S.load_cards()
    groups, problems = S.group(cards, rows)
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
