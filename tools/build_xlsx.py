"""Write site/driver-decider.xlsx and site/driver-decider.csv: every model year the site shows, one row each, from site/data.js.

Run after tools/build_data.py (needs openpyxl). The page links to the file from its footer.
"""
import csv, json
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

js = open("site/data.js", encoding="utf-8").read().strip()
cars = json.loads(js[js.index("=") + 1:].rstrip(";"))

# (header in the file, key in data.js or a function of (car, row), width, number format)
PRICE = lambda c, r: r["KBB private party $"]
COLS = [
    ("Brand", lambda c, r: c["brand"], 11, None),
    ("Model", lambda c, r: c["title"], 16, None),
    ("Generation", lambda c, r: c["gen"], 20, None),
    ("Year", "Year", 7, "0"),
    ("Version", lambda c, r: r.get("variant") or None, 14, None),
    ("Simon's pick", lambda c, r: "★" if r.get("Simon's pick") == "Yes" else None, 8, None),
    ("Price $", PRICE, 10, "#,##0"),
    ("Price source", lambda c, r: "Asking price (this car)" if r.get("asking") else "KBB private party, Very Good", 26, None),
    ("5-year cost $", "5-year cost $", 11, "#,##0"),
    ("Annual insurance $ (Geico)", "Annual insurance $", 12, "#,##0"),
    ("Est. miles", "Est. miles", 10, "#,##0"),
    ("Size", "Size", 11, None),
    ("Body style", "Body style", 14, None),
    ("Engine", "Engine", 16, None),
    ("Transmission", "Transmission", 18, None),
    ("Drive", "Drive", 16, None),
    ("Fuel type", "Gas/Hybrid", 15, None),
    ("Combined MPG", "Combined MPG", 9, "0"),
    ("Annual fuel $", "Annual fuel $", 10, "#,##0"),
    ("Horsepower", "Horsepower", 9, "0"),
    ("Curb weight (lb)", "Curb weight (lb)", 10, "#,##0"),
    ("HP per 1,000 lb", "HP per 1,000 lb", 9, "0"),
    ("Power level", "Power level", 10, None),
    ("Safety level", "Safety level (High/Med/Low)", 10, None),
    ("NHTSA stars", "NHTSA stars", 18, None),
    ("IIHS award", "IIHS award", 34, None),
    ("Serious recalls", "Serious recalls", 40, None),
    ("Reliability", "Reliability (High/Med/Low)", 10, None),
    ("CR reliability (0-100)", "CR reliability (0-100)", 11, "0"),
    ("CR owner satisfaction (0-100)", "CR owner satisfaction (0-100)", 12, "0"),
    ("CR best used pick", "CR best used pick", 10, None),
    ("Annual repair cost $ (RepairPal)", "Annual repair cost $", 12, "#,##0"),
    ("Annual maintenance $", "Annual maintenance $", 12, "#,##0"),
    ("Interior quality", "Interior quality", 12, None),
    ("Bluetooth", "Bluetooth", 16, None),
    ("Backup camera", "Backup camera", 16, None),
    ("Cruise control", "Cruise control", 16, None),
    ("Heated seats", "Heated seats", 16, None),
    ("Keyless entry", "Keyless entry", 16, None),
    ("Push-button start", "Push-button start", 16, None),
    ("USB/aux input", "USB/aux input", 16, None),
    ("Cargo (cu ft)", "Cargo (cu ft)", 9, None),
    ("Rear legroom (in)", "Rear legroom (in)", 9, None),
    ("Turning circle (ft)", "Turning circle (ft)", 9, None),
    ("Number for sale (Autotrader)", "Number for sale (Autotrader)", 11, "#,##0"),
    ("Description", "Description", 34, None),
    ("Summary", "Summary", 50, None),
    ("Notes", "Notes", 50, None),
]

# the site's colors: levels, Consumer Reports scores, number for sale
FILL = {k: PatternFill("solid", fgColor=v) for k, v in
        {"green": "C6EFCE", "yellow": "FFEB9C", "red": "FFC7CE", "gray": "E7E6E6", "blue": "BDD7EE"}.items()}
LEVEL = {"High": "green", "Medium": "yellow", "Low": "red"}
def color(header, v):
    if header in ("Safety level", "Reliability", "Power level"):
        return "gray" if v == "Not rated" else LEVEL.get(v)
    if header.startswith("CR ") and header.endswith("(0-100)"):
        if not isinstance(v, (int, float)): return "gray" if v == "NA" else None
        return "green" if v >= 61 else "yellow" if v >= 41 else "red"
    if header.startswith("Number for sale") and isinstance(v, (int, float)):
        return "green" if v >= 50 else "yellow" if v >= 20 else "red"
    if header == "IIHS award" and isinstance(v, str):
        return ("red" if "Poor" in v else "yellow" if v.startswith("No award") or "Marginal" in v
                else "blue" if v.startswith("Top Safety Pick+") else "green" if v.startswith("Top Safety Pick") else None)
    return None

def value(c, r, key):
    v = key(c, r) if callable(key) else r.get(key)
    if isinstance(v, str):
        v = v.replace("\u2009", " ")
        if v in ("Med", "High", "Low") or "/" in v and set(v.split("/")) <= {"High", "Med", "Low"}:
            v = v.replace("Med", "Medium")  # the site says Medium
    return v

rows = [(c, r) for c in cars for r in c["rows"]]
rows.sort(key=lambda cr: (cr[1]["5-year cost $"] is None, cr[1]["5-year cost $"] or 0))  # the site's default sort

wb = Workbook()
ws = wb.active
ws.title = "Cars"
bold = Font(bold=True)
ws.append([h for h, *_ in COLS])
for c, r in rows:
    ws.append([value(c, r, k) for _, k, _, _ in COLS])
for i, (h, _, w, fmt) in enumerate(COLS, 1):
    col = get_column_letter(i)
    ws.column_dimensions[col].width = w
    ws.cell(1, i).font = bold
    ws.cell(1, i).alignment = Alignment(wrap_text=True, vertical="bottom")
    for cell in ws[col][1:]:
        if fmt and isinstance(cell.value, (int, float)): cell.number_format = fmt
        if w >= 30: cell.alignment = Alignment(wrap_text=True, vertical="top")
        else: cell.alignment = Alignment(vertical="top")
        f = color(h, cell.value)
        if f: cell.fill = FILL[f]
ws.row_dimensions[1].height = 45
ws.freeze_panes = "E2"
ws.auto_filter.ref = ws.dimensions

about = wb.create_sheet("About")
for line in [
    ("Driver Decider", True),
    ("Every model year shown on driverdecider.zombe.es, one row each, sorted by lowest 5-year cost.", False),
    ("", False),
    ("Prices are Kelley Blue Book private-party values in Very Good condition for San Francisco, read in November 2026. "
     "A row whose price source says 'Asking price (this car)' is one specific car: its price is the seller's asking price "
     "and Est. miles is its odometer (KBB ranges for it are in Notes).", False),
    ("The 5-year cost adds California sales tax and license fees, fuel at 12,000 miles a year, and repairs and maintenance "
     "at Bay Area shop rates. Insurance is a Geico quote for one driver and is not in the 5-year cost.", False),
    ("Est. miles is the car's age times 12,000 miles a year. Number for sale is a rough nationwide Autotrader count.", False),
    ("Colors: green High, yellow Medium, red Low, gray not rated. CR scores: 61 and up green, 41-60 yellow, 40 and under red. "
     "Number for sale: 50 and up green, 20-49 yellow, under 20 red.", False),
]:
    about.append([line[0]])
    about.cell(about.max_row, 1).font = Font(bold=line[1], size=14 if line[1] else 11)
    about.cell(about.max_row, 1).alignment = Alignment(wrap_text=True, vertical="top")
about.column_dimensions["A"].width = 110

wb.save("site/driver-decider.xlsx")
# the same table as CSV; the byte-order mark lets Excel read the UTF-8 (the pick star, en dashes)
with open("site/driver-decider.csv", "w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f)
    for row in ws.iter_rows(values_only=True):
        w.writerow(["" if v is None else v for v in row])
print(len(rows), "rows")
