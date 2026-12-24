"""Checks for the data build and the cost math. Run from the repository root:

    python3 -m unittest discover -s tests -v

They don't depend on which cars are in the sheet or what they cost: the rules are tested on made-up rows, and the
real data is only checked for shape (every card has rows, every photo exists, data.js is up to date).
"""
import datetime, json, os, re, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import sitedata as S  # noqa: E402
import added_cars as A  # noqa: E402
import build_data  # noqa: E402

PAGE = open('web/page.html', encoding='utf-8').read()


def row(**kw):
    """A Comparison row with the cells every row needs."""
    x = {'Brand': 'Toyota', 'Model': 'Corolla', 'Year': 2014, 'Description': '11th gen (E170). Sedan. 1.8L, CVT',
         'Body style': 'Sedan', 'KBB private party $': 9000, '5-year cost $': 25000}
    x.update(kw)
    return x


def card(**kw):
    c = {'id': 'corolla11', 'brand': 'Toyota', 'match': 'Corolla', 'title': 'Corolla', 'gen': '11th generation',
         'make': 'toyota', 'model': 'corolla', 'extFile': 'img/a.jpg', 'cardFile': 'img/a_card.jpg', 'intFile': 'img/a_int.jpg'}
    c.update(kw)
    return c


def five_year(price, fuel, repair, maint):
    return price * (1 + S.TAX + S.YEARS * S.VLF) + S.YEARS * fuel + S.YEARS * S.REPAIR_X * (repair + maint)


class CostFiguresMatchThePage(unittest.TestCase):
    """The page explains each car's 5-year cost with its own copy of the figures (COST_PARTS and costTip in
    web/page.html). If one copy changes without the other, the breakdown stops adding up."""

    def test_cost_parts(self):
        buy = re.search(r'\["buy",[^\n]*\* \(([\d.]+) \+ (\d+) \* ([\d.]+)\)', PAGE)
        self.assertIsNotNone(buy, 'COST_PARTS "buy" line not found in web/page.html')
        self.assertAlmostEqual(float(buy.group(1)), 1 + S.TAX)
        self.assertEqual(int(buy.group(2)), S.YEARS)
        self.assertAlmostEqual(float(buy.group(3)), S.VLF)
        fix = re.search(r'\["fix",[^\n]*=> (\d+) \* ([\d.]+) \*', PAGE)
        self.assertIsNotNone(fix, 'COST_PARTS "fix" line not found in web/page.html')
        self.assertEqual(int(fix.group(1)), S.YEARS)
        self.assertAlmostEqual(float(fix.group(2)), S.REPAIR_X)
        fuel = re.search(r'\["fuel",[^\n]*=> (\d+) \*', PAGE)
        self.assertEqual(int(fuel.group(1)), S.YEARS)

    def test_cost_explanation(self):
        tip = PAGE[PAGE.index('const costTip'):PAGE.index('const INS_TIP')]
        self.assertIn(f'{S.TAX * 100:g}% sales tax', tip)
        self.assertIn(f'{S.VLF * 100:g}% of the price', tip)
        self.assertIn(f'{S.MILES:,} miles a year', tip)
        self.assertIn(f'${S.FUEL_PRICE["regular"]:.2f} a gallon', tip)
        self.assertIn(f'${S.FUEL_PRICE["premium"]:.2f} a gallon for premium', tip)
        self.assertIn(f'{round((S.REPAIR_X - 1) * 100)}% added', tip)

    def test_fallback_miles(self):
        self.assertIn(f'* {S.MILES // 1000}) * 1000', PAGE, 'Est. miles fallback in web/page.html no longer uses tools/sitedata.py MILES')


class CostMath(unittest.TestCase):
    def test_derive_five_year_cost(self):
        x = row(**{'KBB private party $': 10000, 'Combined MPG': 30, 'Gas/Hybrid': 'Gas (regular)',
                   'Annual repair cost $': 500, 'Annual maintenance $': 300})
        d = A.derive(x)
        self.assertEqual(d['Annual fuel $'], round(12000 / 30 * 5.75))
        self.assertEqual(d['5-year cost $'], round(five_year(10000, d['Annual fuel $'], 500, 300)))

    def test_premium_fuel(self):
        d = A.derive(row(**{'Combined MPG': 30, 'Gas/Hybrid': 'Gas (premium)'}))
        self.assertEqual(d['Annual fuel $'], round(12000 / 30 * 6.15))

    def test_missing_repair_counts_as_zero(self):
        d = A.derive(row(**{'KBB private party $': 8000, 'Annual fuel $': 2000}))
        self.assertEqual(d['5-year cost $'], round(five_year(8000, 2000, 0, 0)))

    def test_cost_drift(self):
        good = row(**{'KBB private party $': 10000, 'Annual fuel $': 2300, 'Combined MPG': 30, 'Gas/Hybrid': 'Gas (regular)',
                      'Annual repair cost $': 500, 'Annual maintenance $': 300})
        good['5-year cost $'] = round(five_year(10000, 2300, 500, 300))
        self.assertEqual(S.cost_drift([(card(), [(2, good)])]), [])
        off = dict(good, **{'5-year cost $': good['5-year cost $'] + 50})
        out = S.cost_drift([(card(), [(2, good), (3, off)])])
        self.assertEqual(len(out), 1)
        self.assertIn('5-year cost of 1 of 2 rows', out[0]['what'])
        badfuel = dict(good, **{'Annual fuel $': 1000})
        badfuel['5-year cost $'] = round(five_year(10000, 1000, 500, 300))
        out = S.cost_drift([(card(), [(2, badfuel)])])
        self.assertEqual([o['what'].split(' of ')[0] for o in out], ['the yearly fuel cost'])

    def test_est_miles(self):
        self.assertEqual(A.est_miles(2014, datetime.date(2014, 1, 1)), 0)
        self.assertEqual(A.est_miles(2014, datetime.date(2016, 1, 1)), 24000)
        self.assertEqual(A.est_miles(2014, datetime.date(2016, 7, 2)), 30000)


class Levels(unittest.TestCase):
    def test_reliability_bands(self):
        self.assertEqual([A.reliability_level(v) for v in (61, 60, 21, 20, 'NA', None)], ['High', 'Med', 'Med', 'Low', None, None])

    def test_safety_level(self):
        f = A.safety_level
        self.assertEqual(f('5 stars', 'Top Safety Pick'), 'High')
        self.assertEqual(f('4 stars', 'Top Safety Pick+'), 'High')
        self.assertEqual(f('5 stars', 'Top Safety Pick (small overlap front Marginal)'), 'Med')
        self.assertEqual(f('5 stars', 'No award (small overlap front Poor)'), 'Low')
        self.assertEqual(f('Old test: front 4, side 2 stars', 'Top Safety Pick'), 'Low')
        self.assertEqual(f('Not rated', 'Top Safety Pick'), 'Med')
        self.assertEqual(f('', ''), 'Not rated')
        # the newer side test is shown in the cell but not counted
        self.assertEqual(f('5 stars', 'Top Safety Pick (newer side test Poor)'), 'High')

    def test_power_level(self):
        self.assertEqual(A.derive(row(Horsepower=120, **{'Curb weight (lb)': 2600}))['Power level'], 'Low')
        self.assertEqual(A.derive(row(Horsepower=132, **{'Curb weight (lb)': 2600}))['Power level'], 'Med')
        self.assertEqual(A.derive(row(Horsepower=160, **{'Curb weight (lb)': 2600}))['Power level'], 'High')


class SheetRules(unittest.TestCase):
    def test_pick_header_names(self):
        for h in ["Someone's pick", 'Top Pick', 'Top picks', 'top-pick']:
            self.assertEqual(S.header(['Brand', h]), ['Brand', S.PICK], h)
        self.assertEqual(S.header(["Someone's pick", 'Top pick']), ["#Someone's pick", 'Top pick'])

    def test_extra_columns(self):
        self.assertEqual(S.extras(['Brand', 'Year', 'Paint color', '#private note', None]), ['Paint color'])

    def test_rows_find_their_card(self):
        cards = [card(), card(id='mazda3', brand='Mazda', match='Mazda3*', title='Mazda3')]
        rows = [(2, row()), (3, row(Brand='Mazda', Model='Mazda3 Hatchback')), (4, row(Brand='Honda', Model='Fit')),
                (5, row(**{'KBB private party $': None})), (6, row(Year='new')), (7, {'Brand': None})]
        groups, problems = S.group(cards, rows)
        self.assertEqual([(c['id'], [n for n, _ in rs]) for c, rs in groups], [('corolla11', [2]), ('mazda3', [3])])
        why = {n: w for n, _, w in problems}
        self.assertEqual(sorted(why), [4, 5, 6])
        self.assertIn('no card', why[4])
        self.assertIn('KBB private party $ is empty', why[5])
        self.assertIn('Year must be a number', why[6])

    def test_two_cards_match(self):
        _, problems = S.group([card(), card(id='other')], [(2, row())])
        self.assertIn('more than one card', problems[0][2])

    def test_asking_price(self):
        x = row(Notes='Price is the asking price, not KBB. KBB private party at 80,000 miles: Very Good $6,265-$7,690, Excellent $6,515-$8,015.')
        (d,) = S.site_rows(card(), [(2, x)])
        self.assertTrue(d['asking'])
        self.assertEqual(d['kbbRanges'], [['Very Good', 6265, 7690], ['Excellent', 6515, 8015]])
        (d,) = S.site_rows(card(), [(2, row())])
        self.assertNotIn('asking', d)

    def test_site_rows_sorted(self):
        rs = [(2, row(Year=2015, **{'KBB private party $': 9000})), (3, row(Year=2014, **{'KBB private party $': 9500})),
              (4, row(Year=2014, **{'KBB private party $': 8000}))]
        self.assertEqual([(d['Year'], d['KBB private party $']) for d in S.site_rows(card(), rs)], [(2014, 8000), (2014, 9500), (2015, 9000)])


class AddACar(unittest.TestCase):
    def lookup(self, **values):
        v = {'KBB private party $': 9000, 'Description': '11th gen. Sedan', 'Size': 'Compact', 'Gas/Hybrid': 'Gas (regular)', 'Combined MPG': 32}
        v.update(values)
        return {'cars': [{'brand': 'Toyota', 'model': 'Corolla', 'year': 2015, 'trim': 'LE', 'card': 'corolla11', 'values': v}]}

    def tab(self, **kw):
        t = {'Brand': 'Toyota', 'Model': 'Corolla', 'Year': 2015, 'Trim': 'LE', 'Body style': 'Sedan'}
        t.update(kw)
        return {'2': t}

    def test_waiting_until_looked_up(self):
        rows, problems, _ = A.merge(self.tab(), {}, [card()], [])
        self.assertEqual(rows, [])
        self.assertIn('waiting to be looked up', problems[0][2])

    def test_precedence(self):
        # lookup < what the site works out < cells typed on the tab
        lk = self.lookup(**{'5-year cost $': 1, 'Annual insurance $': 5000})
        rows, problems, _ = A.merge(self.tab(**{'Annual insurance $': 4000}), lk, [card()], [])
        self.assertEqual(problems, [])
        (_, x), = rows
        self.assertEqual(x['Annual insurance $'], 4000)
        self.assertGreater(x['5-year cost $'], 9000)
        self.assertEqual(x['_card'], 'corolla11')

    def test_comparison_row_wins(self):
        rows, problems, _ = A.merge(self.tab(), self.lookup(), [card()], [(2, row(Year=2015))])
        self.assertEqual(rows, [])
        self.assertIn('already on the Comparison tab', problems[0][2])


class RealData(unittest.TestCase):
    """The data as it is now, checked for shape only: the sheet decides which cars and prices it holds."""

    @classmethod
    def setUpClass(cls):
        cls.cars = json.loads(re.match(r'window\.CARS=(.*?);\n', open('site/data.js', encoding='utf-8').read(), re.S).group(1))

    def test_data_js_is_up_to_date(self):
        with tempfile.TemporaryDirectory() as d:
            old, build_data.OUT = build_data.OUT, os.path.join(d, 'data.js')
            try:
                build_data.build(quiet=True)
                fresh = open(build_data.OUT, encoding='utf-8').read()
            finally:
                build_data.OUT = old
        self.assertEqual(fresh, open('site/data.js', encoding='utf-8').read(),
                         'site/data.js is not what tools/build_data.py makes from data/: run python3 tools/build_data.py')

    def test_cards(self):
        self.assertGreater(len(self.cars), 0)
        ids = [c['id'] for c in self.cars]
        self.assertEqual(len(ids), len(set(ids)), 'two cards share an id')
        for c in self.cars:
            self.assertRegex(c['id'], r'^[a-z0-9-]+$', 'a card id goes in links and saved picks')
            self.assertTrue(c['rows'], c['id'])
            for f in ('ext', 'card', 'int'):
                self.assertTrue(os.path.exists(os.path.join('site', c[f])), f'{c["id"]}: {c[f]} is missing from site/')

    def test_rows(self):
        for c in self.cars:
            for r in c['rows']:
                where = f'{c["id"]} {r.get("Year")}'
                self.assertIsInstance(r['Year'], int, where)
                self.assertIsInstance(r['KBB private party $'], (int, float), where)
                self.assertIsInstance(r['5-year cost $'], (int, float), where)
                self.assertGreater(r['5-year cost $'], r['KBB private party $'], where)
            # a version is named by year and trim in links (car=golf&vi=2015.se): two the same can't be told apart
            names = [(r['Year'], r.get('variant') or '') for r in c['rows']]
            self.assertEqual(len(names), len(set(names)), f'{c["id"]}: two versions share a year and trim label')


if __name__ == '__main__':
    unittest.main()
