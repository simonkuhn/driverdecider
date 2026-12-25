"""Checks for the outside-link check (tools/check_links.py, tools/site_links.js). Nothing here goes on the network:
the answers of the sites are made up, so these test the rules, not whether today's links work.

    python3 -m unittest discover -s tests -v
"""
import io, json, os, re, subprocess, sys, tempfile, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import check_links as C  # noqa: E402

PAGE = open('web/page.html', encoding='utf-8').read()


def link(site, url='https://example.com/a/2014/', year=2014, **kw):
    return {'site': site, 'url': url, 'year': year, 'car': f'{year} Make Model', 'card': 'card1', 'make': 'make', **kw}


def result(site, state, n=0, why='not found'):
    return {**link(site, f'https://example.com/{site}/{n}'), 'state': state, 'why': why}


def answers(status, final=None, text=''):
    """Make check_web see this answer from the site."""
    return mock.patch.object(C, 'get', lambda url, tries=2: (status, final or url, text))


class LinksComeFromThePage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.links = C.links()

    def test_every_kind_of_link_on_a_car_page_is_listed(self):
        # a made-up car with every link slug filled: today's cards may leave some out
        car = dict(id='card1', title='Model', brand='Make', make='make', model='model', kbbModel='model', iihs='make/model', nhtsa='MODEL',
                   crModel='model', cg='d1', cs=['make/model', [2014]], rows=[{'Year': 2014}, {'Year': 2015}])
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, 'data.js'), 'w') as f: f.write('window.CARS=' + json.dumps([car]))
            self.assertEqual({l['site'] for l in C.links(f.name)}, set(C.SITES))

    def test_a_failure_to_list_the_links_says_why(self):
        with self.assertRaises(SystemExit) as stop: C.links('no-such-file.js')
        self.assertIn('no such file', str(stop.exception))

    def test_links_are_complete_addresses_and_listed_once(self):
        for l in self.links:
            # Carsurvey is the one site without https
            self.assertRegex(l['url'], r'^http://www\.carsurvey\.org/' if l['site'] == 'carsurvey' else r'^https://[a-z.]+/')
        self.assertEqual(len({l['url'] for l in self.links}), len(self.links))

    def test_a_new_kind_of_link_in_the_page_is_not_left_unchecked(self):
        # every link maker the page calls (L.kbb(...), L.cr(...)) must be one the check knows
        used = set(re.findall(r'\bL\.(\w+)\(', PAGE))
        self.assertTrue(used)
        self.assertEqual(used - set(C.SITES), set(), 'add the new link to tools/site_links.js and check_links.SITES')

    def test_nhtsa_links_carry_the_model_name_to_look_up(self):
        for l in (l for l in self.links if l['site'] == 'nhtsa'):
            self.assertTrue(l['nhtsa'] and l['year'] and l['make'], l)
            self.assertIn(f'/vehicle/{l["year"]}/{l["make"].upper()}/', l['url'])


class WhenALinkCountsAsBroken(unittest.TestCase):
    def test_not_found_is_broken(self):
        for status in (404, 410):
            with answers(status):
                self.assertEqual(C.check_web(link('iihs'))[0], 'broken')

    def test_a_site_that_turns_scripts_away_is_never_called_broken(self):
        for status in (0, 403, 429, 500, 503):
            with answers(status):
                self.assertEqual(C.check_web(link('cr'))[0], 'unchecked', status)
        with answers(200, text='<html><title>Verification Required</title>'):
            self.assertEqual(C.check_web(link('cargurus'))[0], 'unchecked')

    def test_a_page_that_loads_works(self):
        with answers(200, text='<title>2014 Make Model</title>'):
            for site in C.SITES:
                if site != 'nhtsa': self.assertEqual(C.check_web(link(site)), ('ok', ''), site)

    def test_kbb_sending_the_link_to_another_year_or_the_car_finder_is_broken(self):
        l = link('kbb', 'https://www.kbb.com/acura/ilx/2009/', 2009)
        with answers(200, 'https://www.kbb.com/acura/ilx/', '<title data-x="">2022 Acura ILX Price, Value &amp; Reviews | Kelley Blue Book</title>'):
            state, why = C.check_web(l)
        self.assertEqual(state, 'broken')
        self.assertIn('2022 Acura ILX', why)
        with answers(200, 'https://www.kbb.com/car-finder/?manufacturers=acura', '<title>Car Finder | Kelley Blue Book</title>'):
            self.assertEqual(C.check_web(l)[0], 'broken')

    def test_kbb_sending_a_one_year_model_to_its_own_page_works(self):
        l = link('kbb', 'https://www.kbb.com/scion/im/2016/', 2016)
        with answers(200, 'https://www.kbb.com/scion/im/', '<title>2016 Scion iM Price, Value &amp; Reviews | Kelley Blue Book</title>'):
            self.assertEqual(C.check_web(l)[0], 'ok')

    def test_cargurus_sending_the_link_back_to_itself_is_broken(self):
        l = link('cargurus', 'https://www.cargurus.com/search?zip=94101&entityId=d0')
        with answers(302):
            self.assertEqual(C.check_web(l)[0], 'broken')

    def test_nhtsa_model_must_be_one_nhtsa_lists_for_the_year(self):
        names = {'X1 SDRIVE28I', 'X1 XDRIVE28I', 'X1 XDRIVE35I', '328I'}
        with mock.patch.object(C, 'nhtsa_models', lambda year, make: (names, '')):
            self.assertEqual(C.check_nhtsa(link('nhtsa', nhtsa='X1 xDrive35i', make='bmw'))[0], 'ok')
            state, why = C.check_nhtsa(link('nhtsa', nhtsa='X1', make='bmw'))
            self.assertEqual(state, 'broken')
            self.assertIn('X1 XDRIVE35I', why)   # the names that look close are offered
            self.assertNotIn('328I', why)

    def test_nhtsa_answering_in_part_never_makes_a_link_broken(self):
        # the ratings list times out, the two recall lists answer: the 2014 X1 is only in the ratings list
        def answer(request, timeout):
            if 'SafetyRatings' in request.full_url: raise OSError('timed out')
            return io.BytesIO(b'{"results": [{"model": "328I"}]}')
        with mock.patch.object(C.urllib.request, 'urlopen', answer), mock.patch.object(C.time, 'sleep'):
            names = C.nhtsa_models(2014, 'BMW', {})
        self.assertEqual(names, ({'328I'}, 'api.nhtsa.gov/SafetyRatings: timed out'))
        with mock.patch.object(C, 'nhtsa_models', lambda year, make: names):
            self.assertEqual(C.check_nhtsa(link('nhtsa', nhtsa='328i', make='bmw'))[0], 'ok')
            state, why = C.check_nhtsa(link('nhtsa', nhtsa='X1 xDrive35i', make='bmw'))
        self.assertEqual(state, 'unchecked')
        self.assertIn('timed out', why)

    def test_no_answer_says_why(self):
        curl = subprocess.CompletedProcess([], 6, b'\n000 https://example.com/', b'curl: (6) Could not resolve host: example.com\n')
        with mock.patch.object(C.subprocess, 'run', return_value=curl), mock.patch.object(C.time, 'sleep'):
            state, why = C.check_web(link('iihs'))
        self.assertEqual(state, 'unchecked')
        self.assertIn('Could not resolve host', why)

    def test_a_site_that_keeps_refusing_is_not_asked_about_the_rest(self):
        asked = []

        def refuse(l):
            asked.append(l)
            return 'unchecked', 'no clear answer (403)'
        with mock.patch.object(C, 'check_web', refuse), mock.patch.object(C, 'PAUSE', 0), mock.patch('sys.stderr'):
            res = C.run([link('cr', f'https://example.com/{n}') for n in range(20)])
        self.assertEqual(len(asked), C.GIVE_UP)
        self.assertEqual({r['state'] for r in res}, {'unchecked'})
        self.assertEqual(len(res), 20)


class TheIssue(unittest.TestCase):
    """report() against a made-up GitHub: one open issue at most, kept in self.issue."""

    def setUp(self):
        self.issue, self.sent = None, []

        def call(method, path, body=None):
            if method == 'GET': return [self.issue] if self.issue else []
            self.sent.append((method, path, body))
            if path == '/issues': self.issue = {'number': 7, 'title': body['title'], 'body': body['body']}
            elif method == 'PATCH' and body.get('state') == 'closed': self.issue = None
            elif method == 'PATCH': self.issue['body'] = body['body']
        p = mock.patch.object(C, 'call', call)
        p.start(); self.addCleanup(p.stop)
        e = mock.patch.dict(os.environ, {'GITHUB_REPOSITORY': 'owner/repo'})
        e.start(); self.addCleanup(e.stop)
        self.fine = [result('iihs', 'ok', n) for n in range(10)]

    def report(self, *more):
        self.sent.clear()
        C.report(self.fine + list(more))
        return [(m, p) for m, p, _ in self.sent]

    def test_no_issue_while_every_link_works(self):
        self.assertEqual(self.report(result('kbb', 'unchecked')), [])

    def test_opens_once_comments_only_on_new_ones_and_closes_when_fixed(self):
        self.assertEqual(self.report(result('kbb', 'broken')), [('POST', '/issues')])
        self.assertEqual(self.sent[0][2]['assignees'], ['owner'])
        self.assertIn('Make Model', self.issue['body'])
        self.assertIn('card `card1`', self.issue['body'])
        self.assertEqual(self.report(result('kbb', 'broken')), [])                       # same again: silent
        self.assertEqual(self.report(result('kbb', 'broken'), result('cr', 'broken')),   # one more: a comment naming it
                         [('PATCH', '/issues/7'), ('POST', '/issues/7/comments')])
        self.assertIn('Consumer Reports', self.sent[1][2]['body'])
        self.assertNotIn('Kelley', self.sent[1][2]['body'])
        self.assertEqual(self.report(result('kbb', 'ok'), result('cr', 'ok')),
                         [('POST', '/issues/7/comments'), ('PATCH', '/issues/7')])
        self.assertIsNone(self.issue)

    def test_a_reported_link_that_could_not_be_checked_this_time_stays_reported(self):
        self.report(result('kbb', 'broken'))
        self.report(result('kbb', 'unchecked'))
        self.assertIsNotNone(self.issue)
        self.assertIn('Kelley Blue Book', self.issue['body'])
        self.report(result('kbb', 'ok'))
        self.assertIsNone(self.issue)

    def test_a_run_for_some_sites_leaves_the_others_as_they_were(self):
        self.report(result('kbb', 'broken'), result('cr', 'broken'))
        C.report([result('cr', 'ok')], [s for s in C.SITES if s != 'cr'])
        self.assertIsNotNone(self.issue)
        self.assertIn('Kelley Blue Book', self.issue['body'])
        self.assertNotIn('Consumer Reports', self.issue['body'])
        C.report([result('kbb', 'ok')], [s for s in C.SITES if s != 'kbb'])
        self.assertIsNone(self.issue)

    def test_most_of_a_site_failing_at_once_is_one_line_not_one_per_link(self):
        self.report(*[result('cr', 'broken', n) for n in range(8)], result('cr', 'ok', 9))
        lines = [l for l in self.issue['body'].splitlines() if l.startswith('- ')]
        self.assertEqual(len(lines), 1)
        self.assertIn('8 of its 9 links', lines[0])


if __name__ == '__main__':
    unittest.main()
