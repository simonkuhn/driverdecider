"""Write the site's current data as an Excel file laid out for the Google Sheet.

    python3 tools/export_sheet.py out.xlsx

Tabs: Comparison (one row per model year), Cards (one row per card on the site), Add a car and How to edit.
Upload the file to Google Drive and open it with Google Sheets to start the sheet; import_sheet.py reads it back.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
import sitedata as S
import added_cars as A
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment

HELP = [
    "How the site follows this sheet",
    "",
    "The site updates about two minutes after an edit (Driver Decider > Update site now does it at once), and checks the sheet once a day as a backup.",
    "If the sheet looks broken (a tab or column renamed or deleted, or most rows gone), the site keeps its last good version.",
    "",
    "Comparison tab: one row per model year (and trim). Keep the column names as they are.",
    "  A row needs Brand, Model, Year, Description, Body style, KBB price and 5-year cost to be on the site.",
    "  It goes on the card whose Brand and Model match it on the Cards tab (and Description start or Body style, where the card gives one).",
    "  'Site trim label' is the version name shown beside the year, such as SE or Hatchback. Leave it blank if there is none.",
    "  Type NA where a source has no figure. Blank cells are listed as missing data and filled in later.",
    "",
    "Cards tab: one row per card on the site, usually one car generation.",
    "  Model: the model name in the Comparison tab. End it with * to match every model that starts that way (Mazda3* matches Mazda3 2.0 and 2.5).",
    "  Photo links: paste a link to a photo (Wikimedia Commons page, a Google Drive file shared as 'Anyone with the link', or a direct image link).",
    "  The site copies and resizes the photo, so it stays up if the link dies. Leave the link blank to keep the photo the site has now.",
    "  A new card without a photo shows a plain gray picture until a link is added.",
    "  Show whole photo: Yes shrinks the photo to fit the card instead of filling it.",
    "  The link slugs build the links to KBB, Consumer Reports, RepairPal, IIHS, NHTSA, CarGurus and Carsurvey: copy them from a similar card.",
    "",
    "Add a car tab: the easy way to add a car. Type one row per model year: Brand, Model, Year, Trim and Body style.",
    "  Row 1 holds the column names, one per cell. Keep them as they are.",
    "  That is all it needs. Specs, safety ratings, the KBB price, insurance and a photo are looked up for you, and the site works out",
    "  the costs, levels and links itself. The car shows on the site once it has been looked up (usually within a day), not right away.",
    "  Until then it is listed under 'Missing data on the site' as waiting.",
    "  Fill the Consumer Reports scores and a one-line Summary when you have them: they are yours to give, not looked up.",
    "  Top pick: type Yes to give the car a gold star. Notes: anything worth knowing that no other column says.",
    "  To correct a looked-up value, add a column here named like the Comparison column (such as Combined MPG) and type the value:",
    "  what you type here always wins. A row for the same car and trim on the Comparison tab wins over this tab.",
    "  Anything on this tab that can't be read is listed under 'Missing data on the site', with the reason.",
]
ADD_COLUMNS = A.KEYS + ['CR reliability (0-100)', 'CR owner satisfaction (0-100)', 'Summary', 'Top pick', 'Notes']


def head_style(ws):
    for c in ws[1]:
        c.font = Font(bold=True); c.fill = PatternFill('solid', fgColor='E8E8E8'); c.alignment = Alignment(wrap_text=True, vertical='top')
    ws.freeze_panes = 'A2'


def main(out):
    head, rows = S.load_rows()
    cards = S.load_cards()
    groups, _ = S.group(cards, rows)
    trims = {}
    for c, rs in groups:
        bodies = {x.get('Body style') for _, x in rs}
        for n, x in rs:
            t = S.variant(c, x, bodies)
            base = (x.get('Model') or '')[len(c['match']) - 1:].strip() if c['match'].endswith('*') else ''
            trims[n] = t if t != base else None
    wb = Workbook()
    ws = wb.active; ws.title = 'Comparison'
    extra = S.extras(head)
    ws.append(S.COLUMNS + [S.TRIM] + extra)
    for n, x in rows:
        ws.append([S.clean(x.get(k)) for k in S.COLUMNS] + [trims.get(n, x.get(S.TRIM))] + [S.clean(x.get(k)) for k in extra])
    head_style(ws)
    wc = wb.create_sheet('Cards')
    wc.append([h.rstrip('*') for h, _ in S.CARD_COLUMNS])
    for c in cards:
        r = []
        for _, k in S.CARD_COLUMNS:
            v = c.get(k)
            if k == 'contain': v = 'Yes' if v else 'No'
            if k == 'csYears': v = ', '.join(str(y) for y in v or [])
            r.append(v if v not in ('', None) else None)
        wc.append(r)
    head_style(wc)
    wa = wb.create_sheet(A.TAB)
    added = A.load(A.ROWS, {})
    names = ADD_COLUMNS + sorted({k for t in added.values() for k in t} - set(ADD_COLUMNS))  # with the corrections people typed
    wa.append(names)
    for n in sorted(added, key=int): wa.append([added[n].get(k) for k in names])
    head_style(wa)
    wh = wb.create_sheet('How to edit')
    for line in HELP: wh.append([line])
    wh['A1'].font = Font(bold=True, size=14); wh.column_dimensions['A'].width = 140
    wb.save(out)
    print('wrote', out, len(rows), 'rows,', len(cards), 'cards')


if __name__ == '__main__':
    main(sys.argv[1])
