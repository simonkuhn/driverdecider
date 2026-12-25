"""Notice when the Google Sheet stops telling the site about edits.

    python3 tools/ping_check.py sheet.xlsx 2026-12-25T23:31:46Z    # the downloaded sheet, and when it last pinged

The script in the sheet (google-sheet/ping-site.gs) pings the sheet-sync workflow about a minute after an edit. When the
script's GitHub token ends, the pings stop without a word and edits wait for the daily run. So every run compares what is
typed in the sheet with the run before: a change without any ping in the last day was not announced. That alone is no
alarm, because the edit may be a minute old and its ping on the way. If no ping has come by the next daily run either,
report_gaps.py puts warning() on the "Missing data on the site" issue. The sheet's next ping takes it off again.

data/ping-check.json, written by the workflow only: {"sheet": a hash of what is typed in the tabs the site uses,
"unannounced": when a change without a ping was found, or null}.
"""
import hashlib, json, os, re, sys, zipfile
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo
sys.path.insert(0, os.path.dirname(__file__))
import sitedata as S
import added_cars as A

STATE = 'data/ping-check.json'
FIX = 'https://github.com/simonkuhn/driverdecider#when-the-sheet-stops-pinging'


def now():
    """The time, written the way GitHub writes it."""
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def when(t):
    return datetime.strptime(t, '%Y-%m-%dT%H:%M:%S%z')


def load():
    return json.load(open(STATE)) if os.path.exists(STATE) else {'sheet': None, 'unannounced': None}


# ---- what is typed in the sheet ----

def typed(v):
    """A cell as it was typed. A formula counts as its text: its value can change on its own (today's date)."""
    v = getattr(v, 'text', v)  # openpyxl's array formula
    if isinstance(v, str):
        # a function only Google has arrives as __xludf.DUMMYFUNCTION("the formula"), with its last value beside it
        return ' '.join(re.findall(r'__xludf\.DUMMYFUNCTION\("((?:[^"]|"")*)"\)', v)) or v.strip() or None
    return str(v) if isinstance(v, (date, time, timedelta)) else S.clean(v)


def cells(ws):
    """What is typed on a tab, without the columns whose name starts with # (the site never uses them)."""
    rows = [[typed(v) for v in r] for r in ws.iter_rows(values_only=True)]
    own = {i for i, h in enumerate(rows[0]) if str(h).startswith('#')} if rows else set()
    rows = [[v for i, v in enumerate(r) if i not in own] for r in rows]
    # the empty cells and rows after the last filled one are not typed: Google may send more or fewer of them
    for r in rows:
        while r and r[-1] is None: r.pop()
    while rows and not rows[-1]: rows.pop()
    return rows


def fingerprint(path):
    """A hash of what is typed in the tabs the site uses. None if the sheet could not be downloaded."""
    if not zipfile.is_zipfile(path): return None
    from openpyxl import load_workbook
    book = load_workbook(path, read_only=True).worksheets  # no data_only: formulas, not their values
    named = {A.low(ws.title): ws for ws in book}
    tabs = [named.get('comparison'), named.get('assumptions'), named.get('cards'), A.find_tab(book)]
    return hashlib.sha256(json.dumps([cells(ws) if ws else None for ws in tabs]).encode()).hexdigest()


# ---- was the change announced? ----

def check(state, sheet, at, ping):
    """data/ping-check.json after a run at this time. sheet: its fingerprint, or None. ping: when the sheet last pinged,
    or None. Any ping in the day before a change counts as its announcement, so an update that failed is no alarm."""
    heard = lambda t: ping is not None and when(ping) > when(t) - timedelta(days=1)
    found = state['unannounced']
    if found and heard(found): found = None
    if not found and sheet and state['sheet'] and sheet != state['sheet'] and not heard(at): found = at
    return {'sheet': sheet or state['sheet'], 'unannounced': found}


def warning():
    """What the missing-data issue says about it, '' when there is nothing to say. The same text every day, so that
    GitHub emails once."""
    found = load()['unannounced']
    if not found or when(now()) - when(found) < timedelta(hours=1): return ''  # its ping may still be on the way
    day = when(found).astimezone(ZoneInfo('America/Los_Angeles'))
    return ('**The sheet seems to have stopped telling the site about edits.** '
            f'On {day:%B} {day.day} an edit turned up that it had not announced, and no ping has come since. Until one does, '
            "edits go live once a day, with the daily check. The likely cause: the GitHub token in the sheet's script has ended. "
            f"[How to fix it]({FIX}). This warning goes away with the sheet's next ping.")


def main(path, ping=''):
    old = load()
    new = check(old, fingerprint(path), now(), ping or None)
    if new != old: json.dump(new, open(STATE, 'w'), indent=1)
    print(f'The sheet last pinged: {ping or "never"}.',
          f'An edit without a ping was found {new["unannounced"]}.' if new['unannounced'] else 'No edit is waiting for a ping.')


if __name__ == '__main__':
    main(*sys.argv[1:])
