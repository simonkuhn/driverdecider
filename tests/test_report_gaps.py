"""Checks for the "Missing data on the site" issue (tools/report_gaps.py), against a made-up GitHub.

    python3 -m unittest discover -s tests -v
"""
import json, os, sys, tempfile, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import ping_check  # noqa: E402
import report_gaps as R  # noqa: E402


def empty(row, car, *cells, **more):
    return dict(row=row, car=car, what='empty: ' + ', '.join(cells), cells=list(cells), **more)


class WhatCountsAsNew(unittest.TestCase):
    """A comment on the issue sends an email, so it names only what was not missing before."""

    def setUp(self):
        self.issue, self.comments = None, []

        def call(method, path, body=None):
            if method == 'GET': return [self.issue] if self.issue else []
            if path == '/issues': self.issue = {'number': 3, 'title': body['title'], 'body': body['body']}
            elif path.endswith('/comments'): self.comments.append(body['body'])
            elif body.get('state') == 'closed': self.issue = None
            else: self.issue['body'] = body['body']
        p = mock.patch.object(R, 'call', call)
        p.start(); self.addCleanup(p.stop)
        e = mock.patch.dict(os.environ, {'GITHUB_REPOSITORY': 'owner/repo'})
        e.start(); self.addCleanup(e.stop)

    def report(self, *gaps, err='', ping=''):
        """Run the report on these lines, and return the comments it posted. ping: what tools/ping_check.py warns about."""
        self.comments.clear()
        with tempfile.TemporaryDirectory() as d:
            os.mkdir(os.path.join(d, 'data'))
            with open(os.path.join(d, 'data/gaps.json'), 'w') as f: json.dump(gaps, f)
            with open(os.path.join(d, 'import-error.txt'), 'w') as f: f.write(err)
            os.chdir(d)
            try:
                with mock.patch.object(sys, 'argv', ['report_gaps.py', 'import-error.txt']), \
                        mock.patch.object(ping_check, 'warning', return_value=ping): R.main()
            finally:
                os.chdir(ROOT)
        return list(self.comments)

    def test_opens_stays_silent_and_closes(self):
        self.assertEqual(self.report(), [])
        self.assertIsNone(self.issue)
        self.assertEqual(self.report(empty(12, '2014 BMW X1', 'Summary')), [])  # the new issue itself sends the email
        self.assertIn('- **2014 BMW X1** (row 12): empty: Summary', self.issue['body'])
        self.assertEqual(self.report(empty(12, '2014 BMW X1', 'Summary')), [])
        self.assertEqual(self.report(), ['Nothing is missing any more.'])
        self.assertIsNone(self.issue)

    def test_sorting_the_sheet_is_not_new(self):
        twin = lambda a, b: [dict(row=b, car='2016 VW Golf', what=f'left off the site: the same car is on row {a}. Delete one of the two rows')]
        self.report(empty(12, '2014 BMW X1', 'Summary'), empty(30, '2013 Honda Civic', 'Summary'), *twin(4, 9))
        self.assertEqual(self.report(empty(40, '2014 BMW X1', 'Summary'), empty(7, '2013 Honda Civic', 'Summary'), *twin(20, 21)), [])
        self.assertIn('**2014 BMW X1** (row 40)', self.issue['body'])  # the list itself has today's row numbers

    def test_one_more_car_is_not_a_new_cost_warning(self):
        drift = lambda n: dict(car='Cost breakdown', what=f'the 5-year cost of 1 of {n} rows (2014 BMW X1) does not match the figures')
        self.report(drift(74))
        self.assertEqual(self.report(drift(75)), [])

    def test_filling_one_of_two_cells_is_not_new(self):
        self.report(empty(12, '2014 BMW X1', 'Summary', 'HP per 1,000 lb', 'Engine'))
        self.assertEqual(self.report(empty(12, '2014 BMW X1', 'HP per 1,000 lb', 'Engine')), [])
        # and one more names just that one
        self.assertEqual(self.report(empty(12, '2014 BMW X1', 'Summary', 'HP per 1,000 lb', 'Engine')),
                         ['Newly missing:\n- **2014 BMW X1** (row 12): empty: Summary'])

    def test_a_second_row_of_the_same_name_is_new(self):
        self.report(empty(12, '2016 Volkswagen Golf', 'Summary'))
        self.assertEqual(self.report(empty(12, '2016 Volkswagen Golf', 'Summary'), empty(13, '2016 Volkswagen Golf', 'Summary')),
                         ['Newly missing:\n- **2016 Volkswagen Golf** (row 13): empty: Summary'])

    def test_a_sheet_that_could_not_be_used(self):
        self.assertEqual(self.report(err='The sheet has no "Cards" tab.'), [])
        self.assertIn('The sheet has no "Cards" tab.', self.issue['body'])
        self.assertEqual(self.report(err='The sheet has no "Cards" tab.'), [])
        self.assertEqual(self.report(err='Another reason.'), ['The latest change to the sheet is not on the site: Another reason.'])

    def test_a_sheet_that_stopped_pinging(self):
        self.assertEqual(self.report(ping='No pings.'), [])  # the new issue itself sends the email
        self.assertIn('> No pings.', self.issue['body'])
        self.assertNotIn('These cells are empty', self.issue['body'])
        self.assertEqual(self.report(ping='No pings.'), [])
        self.assertEqual(self.report(), ['Nothing is missing any more. The sheet pings the site again, so edits go live within minutes.'])
        self.assertIsNone(self.issue)

    def test_pings_that_stop_while_a_cell_is_empty(self):
        gap = empty(12, '2014 BMW X1', 'Summary')
        self.report(gap)
        self.assertIn('within a few minutes', self.issue['body'])
        self.assertEqual(self.report(gap, ping='No pings.'), ['No pings.'])  # and not the old gap again
        self.assertIn('with its daily check', self.issue['body'])
        self.assertEqual(self.report(gap, ping='No pings.'), [])
        self.assertEqual(self.report(gap), [])
        self.assertNotIn('No pings.', self.issue['body'])
        self.assertEqual(self.report(), ['Nothing is missing any more.'])


if __name__ == '__main__':
    unittest.main()
