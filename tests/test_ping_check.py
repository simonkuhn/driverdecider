"""Checks that the site notices when the Google Sheet stops announcing its edits (tools/ping_check.py), and what the
"Missing data on the site" issue says about it (tools/report_gaps.py). Run from the repository root:

    python3 -m unittest discover -s tests -v

GitHub, the time and the downloaded sheet are stand-ins: nothing goes on the network.
"""
import contextlib, io, json, os, sys, tempfile, types, unittest, zipfile
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import ping_check as P  # noqa: E402
import report_gaps as R  # noqa: E402

GAP = {'car': '2014 Toyota Corolla', 'row': 7, 'what': 'empty: Combined MPG'}


class Formula:
    """A cell with a formula: openpyxl hands over its text or, with data_only=True, its last value."""
    def __init__(self, text, value):
        self.text, self.value = text, value


class Tab:
    def __init__(self, title, *rows):
        self.title, self.rows = title, rows


class Workbook:
    """The downloaded sheet, as openpyxl hands it over."""
    def __init__(self, tabs, data_only=False, read_only=False):
        show = lambda v: (v.value if data_only else v.text) if isinstance(v, Formula) else v
        self.worksheets = [types.SimpleNamespace(title=t.title, iter_rows=lambda values_only=True, t=t: iter([tuple(map(show, r)) for r in t.rows])) for t in tabs]


@contextlib.contextmanager
def project():
    """An empty project folder to run the tools in, so the real data is left alone."""
    with tempfile.TemporaryDirectory() as d:
        os.mkdir(os.path.join(d, 'data')); os.chdir(d)
        try: yield
        finally: os.chdir(ROOT)


def fingerprint(*tabs):
    with tempfile.NamedTemporaryFile(suffix='.xlsx') as f:
        zipfile.ZipFile(f, 'w').close()  # an .xlsx is a zip file
        f.flush()
        with mock.patch.dict(sys.modules, openpyxl=types.SimpleNamespace(load_workbook=lambda path, **kw: Workbook(tabs, **kw))):
            return P.fingerprint(f.name)


class WhatCountsAsAnEdit(unittest.TestCase):
    NAMES = ['Brand', 'Year', 'Est. miles', '#my notes', 'Summary']

    def sheet(self, miles=Formula('=ROUND((TODAY()-DATE(B2,1,1))/365.25*Assumptions!$B$19,-3)', 143000), price=9000, note='call Bob',
              summary='Easy to park', per_year=12000, more=()):
        return [Tab('Comparison', self.NAMES + ['KBB'], ['Toyota', 2014, miles, note, summary, price], *more),
                Tab('Assumptions', ['Miles a year', per_year]), Tab('Cards', ['Card id', 'corolla11']), Tab('How to edit', ['Read me'])]

    def same(self, *tabs):
        self.assertEqual(fingerprint(*tabs), fingerprint(*self.sheet()))

    def edit(self, *tabs):
        self.assertNotEqual(fingerprint(*tabs), fingerprint(*self.sheet()))

    def test_typed_cells_are_edits(self):
        self.edit(*self.sheet(price=8900))
        self.edit(*self.sheet(per_year=10000))
        self.edit(*self.sheet(miles=Formula('=ROUND(B2,-3)', 143000)))
        self.edit(*self.sheet(more=[['Honda', 2013]]))
        self.edit(*self.sheet(), Tab('Add a car', ['Brand'], ['Honda']))

    def test_a_value_that_moves_by_itself_is_not(self):
        self.same(*self.sheet(miles=Formula(self.sheet()[0].rows[1][2].text, 144000)))

    def test_a_function_only_google_has(self):
        google = lambda formula, last: Formula(f'=IFERROR(__xludf.DUMMYFUNCTION("{formula}"),{last})', last)
        once = fingerprint(*self.sheet(miles=google('GOOGLEFINANCE(""CURRENCY:EURUSD"")', 1.17)))
        self.assertEqual(once, fingerprint(*self.sheet(miles=google('GOOGLEFINANCE(""CURRENCY:EURUSD"")', 1.18))))
        self.assertNotEqual(once, fingerprint(*self.sheet(miles=google('GOOGLEFINANCE(""CURRENCY:GBPUSD"")', 1.17))))

    def test_an_array_formula_is_its_text(self):
        """openpyxl hands over an object with the text, a new one each time."""
        self.assertEqual(P.typed(Formula('=B2:B75*2', 1)), P.typed(Formula('=B2:B75*2', 1)))
        self.assertNotEqual(P.typed(Formula('=B2:B75*2', 1)), P.typed(Formula('=B2:B75*3', 1)))

    def test_columns_and_tabs_the_site_does_not_use(self):
        self.same(*self.sheet(note='call Ann'))
        self.same(*self.sheet()[:3], Tab('How to edit', ['Read this first']), Tab('Scratch', [1, 2, 3]))
        self.same(*reversed(self.sheet()))

    def test_empty_cells_and_number_formats(self):
        self.same(*self.sheet(price=9000.0, summary=' Easy to park ', more=[[None, None], ['', ' ']]))

    def test_no_sheet(self):
        with tempfile.NamedTemporaryFile() as f:
            f.write(b'<html>Sign in</html>'); f.flush()
            self.assertIsNone(P.fingerprint(f.name))
        self.assertIsNone(P.fingerprint('no-such-file.xlsx'))


class WasItAnnounced(unittest.TestCase):
    """Runs one after another, each on the sheet as it is at that time."""
    MON, TUE, WED = '2026-12-28T18:38:00Z', '2026-12-29T18:51:00Z', '2026-12-30T18:36:00Z'  # the daily runs

    def runs(self, *runs):
        """What the issue is told after each (time, sheet, last ping); the first run only gets to know the sheet."""
        told = []
        with project():
            for at, sheet, ping in [('2026-12-27T18:40:00Z', 'a', None), *runs]:
                with mock.patch.object(P, 'now', return_value=at), mock.patch.object(P, 'fingerprint', return_value=sheet), \
                        contextlib.redirect_stdout(io.StringIO()):
                    P.main('sheet.xlsx', ping or '')
                    told.append(P.warning())
        return told

    def test_nothing_changed(self):
        self.assertEqual(self.runs((self.MON, 'a', None), (self.TUE, 'a', None)), ['', '', ''])

    def test_a_ping_announces_the_edit(self):
        ping = '2026-12-28T20:00:00Z'
        self.assertEqual(self.runs((self.MON, 'a', None), (ping, 'b', ping), (self.TUE, 'b', ping), (self.WED, 'b', ping)), [''] * 5)
        # nothing is noted either, so an ordinary edit makes no extra commit
        self.assertEqual(P.check({'sheet': 'a', 'unannounced': None}, 'b', ping, ping), {'sheet': 'b', 'unannounced': None})

    def test_edit_just_before_the_daily_run(self):
        """The daily run sees the edit first; its ping comes a minute later. No run says anything."""
        ping = '2026-12-28T18:39:00Z'
        self.assertEqual(self.runs((self.MON, 'b', None), (ping, 'b', ping), (self.TUE, 'b', ping)), [''] * 4)
        # also when that ping's update failed, so that only the next daily run sees it
        self.assertEqual(self.runs((self.MON, 'b', None), (self.TUE, 'b', ping)), [''] * 3)

    def test_edit_without_a_ping(self):
        """Told by the next daily run, not by the one that found it, and in the same words from then on."""
        found, told, later = self.runs((self.MON, 'b', '2026-12-20T10:00:00Z'), (self.TUE, 'b', '2026-12-20T10:00:00Z'), (self.WED, 'c', '2026-12-20T10:00:00Z'))[1:]
        self.assertEqual(found, '')
        self.assertIn('once a day', told)
        self.assertIn('On December 28', told)
        self.assertEqual(later, told)  # the first edit's date, however many come after it

    def test_a_sheet_that_never_pinged(self):
        self.assertIn('On December 28', self.runs((self.MON, 'b', None), (self.TUE, 'b', None))[-1])

    def test_the_next_ping_ends_it(self):
        ping = '2026-12-29T21:00:00Z'
        self.assertEqual(self.runs((self.MON, 'b', None), (self.TUE, 'b', None), (ping, 'b', ping), (self.WED, 'b', ping))[-2:], ['', ''])

    def test_ping_came_but_its_update_failed(self):
        """The daily run is then the first to see the edit, hours after its ping."""
        ping = '2026-12-28T09:00:00Z'
        self.assertEqual(self.runs((self.MON, 'b', ping), (self.TUE, 'b', ping)), [''] * 3)

    def test_sheet_not_downloaded(self):
        """That run can't tell; the next one compares with the last sheet that was read."""
        self.assertEqual(self.runs((self.MON, None, None), (self.TUE, 'a', None)), [''] * 3)
        self.assertIn('On December 29', self.runs((self.MON, None, None), (self.TUE, 'b', None), (self.WED, None, None))[-1])

    def test_the_date_is_the_owners(self):
        """An evening in California is the next day in GitHub's time."""
        self.assertIn('On December 28', self.runs(('2026-12-29T03:00:00Z', 'b', None), (self.TUE, 'b', None))[-1])


class GitHub:
    """The repository's issues, as far as tools/report_gaps.py uses them. mails: what GitHub emails, new issues and comments."""
    def __init__(self):
        self.issue, self.mails = None, []

    def call(self, method, path, body=None):
        if method == 'GET': return [self.issue] if self.issue else []
        if path == '/issues': self.issue = {'number': 1, 'title': body['title'], 'body': body['body']}
        if method == 'POST': self.mails.append(body['body'])
        elif body.get('state') == 'closed': self.issue = None
        else: self.issue.update(body)


class ToldOnTheIssue(unittest.TestCase):
    def setUp(self):
        self.github = GitHub()

    def report(self, warning, *gaps):
        """The emails one run sends."""
        self.github.mails = []
        with project():
            json.dump(gaps, open('data/gaps.json', 'w'))
            with mock.patch.object(P, 'warning', return_value=warning), mock.patch.object(R, 'call', self.github.call), \
                    mock.patch.object(sys, 'argv', ['report_gaps.py', 'import-error.txt']), mock.patch.dict(os.environ, GITHUB_REPOSITORY='owner/repo'):
                R.main()
        return self.github.mails

    def test_pings_arrive_and_nothing_is_missing(self):
        self.assertEqual((self.report(''), self.github.issue), ([], None))

    def test_told_once(self):
        mail, = self.report('No pings.')
        self.assertIn('> No pings.', mail)
        self.assertNotIn('These cells are empty', mail)
        self.assertEqual(self.report('No pings.'), [])
        self.assertEqual(self.report(''), ['Nothing is missing any more. The sheet pings the site again, so edits go live within minutes.'])
        self.assertIsNone(self.github.issue)

    def test_next_to_missing_data(self):
        mail, = self.report('', GAP)
        self.assertIn('within a few minutes', mail)
        self.assertEqual(self.report('No pings.', GAP), ['No pings.'])  # not the old gap again
        self.assertIn('> No pings.', self.github.issue['body'])
        self.assertIn('with its daily check', self.github.issue['body'])
        self.assertEqual(self.report('No pings.', GAP), [])
        self.assertEqual(self.report('', GAP), [])
        self.assertNotIn('No pings.', self.github.issue['body'])
        self.assertEqual(self.report(''), ['Nothing is missing any more.'])

    def test_an_issue_from_before_this_check(self):
        self.github.issue = {'number': 1, 'title': R.TITLE, 'body': f'Text\n{R.MARK}{json.dumps({"keys": [R.line(GAP)], "err": ""})} -->\n'}
        self.assertEqual(self.report('', GAP), [])
        self.assertEqual(self.report('No pings.', GAP), ['No pings.'])


if __name__ == '__main__':
    unittest.main()
