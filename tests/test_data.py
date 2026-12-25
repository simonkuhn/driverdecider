"""Checks for the data build and the cost math. Run from the repository root:

    python3 -m unittest discover -s tests -v

They don't depend on which cars are in the sheet or what they cost: the rules are tested on made-up rows, and the
real data is only checked for shape (every card has rows, every photo exists, data.js is up to date).
"""
import contextlib, io, json, os, re, shutil, sys, tempfile, types, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import sitedata as S  # noqa: E402
import added_cars as A  # noqa: E402
import build_data  # noqa: E402
import import_sheet  # noqa: E402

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


class Sheet:
    """A tab of the Google Sheet, as openpyxl hands it over."""
    def __init__(self, title, *rows):
        self.title, self.rows = title, rows

    def iter_rows(self, values_only=True):
        return iter(self.rows)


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

    def test_est_miles_is_left_to_the_page(self):
        # it depends on the day, so in data.js it would make the same data build differently next month
        self.assertNotIn('Est. miles', A.derive(row()))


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

    def test_same_car_or_another_trim(self):
        # the Comparison tab writes the trim in the model's name, the site trim label or the priced trim
        have = [(2, row(Model='Golf SE', Year=2016, **{'Body style': 'Hatchback', 'Priced trim': 'TSI SE, 4-door hatchback'})),
                (3, row(Model='Accord', Year=2014, **{'Priced trim': 'LX, 4-door sedan'})),
                (4, row(Model='Impreza', Year=2015, **{'Body style': 'Sedan or hatchback', 'Priced trim': '2.0i, 4-door sedan'}))]
        same = lambda model, year, trim, body: A.on_comparison({'Brand': 'toyota', 'Model': model, 'Year': year, 'Body style': body}, trim, have)
        self.assertTrue(same('Golf', 2016, 'SE', 'Hatchback'))
        self.assertFalse(same('Golf', 2016, 'S', 'Hatchback'))
        self.assertFalse(same('Golf', 2015, 'SE', 'Hatchback'))
        self.assertTrue(same('accord', 2014, None, 'Sedan'))
        self.assertTrue(same('Accord', 2014, 'lx', None))
        self.assertFalse(same('Accord', 2014, 'EX-L', 'Sedan'))
        self.assertTrue(same('Impreza', 2015, '2.0i', 'Hatchback'))
        self.assertFalse(same('Impreza', 2015, '2.0i', 'Convertible'))

    def test_year_must_be_one_year(self):
        for year in ('2015-2016', '2015, 2016', 15, '1905-07-08T00:00:00'):
            rows, problems, _ = A.merge(self.tab(Year=year), self.lookup(), [card()], [])
            self.assertEqual(rows, [], year)
            self.assertIn('one row for each', problems[0][2], year)
        self.assertEqual(len(A.merge(self.tab(Year='2015'), self.lookup(), [card()], [])[0]), 1)

    def test_same_car_typed_twice(self):
        t = self.tab()
        t['5'] = dict(t['2'], Model='corolla ')
        rows, problems, _ = A.merge(t, self.lookup(), [card()], [])
        self.assertEqual([n for n, _ in rows], [2])
        self.assertEqual([(n, why) for n, _, why in problems], [(5, 'the same car is on row 2: delete one of the two rows')])

    def test_sedan_and_hatchback_of_one_trim(self):
        # each has its own lookup, and its own name beside the year
        t = self.tab()
        t['3'] = dict(t['2'], **{'Body style': 'Hatchback'})
        lk = self.lookup()
        lk['cars'][0]['body'] = 'Sedan'
        rows, problems, _ = A.merge(t, lk, [card()], [])
        self.assertEqual([(n, x[S.TRIM]) for n, x in rows], [(2, 'LE')])
        self.assertIn('waiting to be looked up', problems[0][2])
        hatch = self.lookup(**{'KBB private party $': 9500})['cars'][0]
        lk['cars'].append(dict(hatch, body='hatchback'))
        rows, problems, _ = A.merge(t, lk, [card()], [])
        self.assertEqual(problems, [])
        self.assertEqual([(x['KBB private party $'], x[S.TRIM]) for _, x in rows], [(9000, 'LE Sedan'), (9500, 'LE Hatchback')])

    def test_lookup_can_label_the_trim(self):
        (_, x), = A.merge(self.tab(), self.lookup(**{S.TRIM: 'LE Eco'}), [card()], [])[0]
        self.assertEqual(x[S.TRIM], 'LE Eco')
        (_, x), = A.merge(self.tab(**{S.TRIM: 'Mine'}), self.lookup(**{S.TRIM: 'LE Eco'}), [card()], [])[0]
        self.assertEqual(x[S.TRIM], 'Mine')


class AddACarTab(unittest.TestCase):
    """Reading the tab as people type it: small slips are read as they were meant, the rest is told."""
    NAMES = ('Brand', 'Model', 'Year', 'Trim', 'Body style', 'CR reliability (0-100)', 'Top pick', 'Notes')
    CAR = ('Honda', 'Fit', 2016, 'LX', 'Hatchback')
    READ = {'2': {'Brand': 'Honda', 'Model': 'Fit', 'Year': 2016, 'Trim': 'LX', 'Body style': 'Hatchback'}}

    def read(self, *rows, **kw):
        return A.read_tab(Sheet('Add a car', *rows), **kw)

    def test_as_intended(self):
        self.assertEqual(self.read(self.NAMES, self.CAR), (self.READ, []))
        # empty rows are skipped, and a row keeps its number in the sheet
        self.assertEqual(self.read(self.NAMES, (), (None, ' '), self.CAR), ({'4': self.READ['2']}, []))

    def test_tab_name(self):
        for name in ('Add a car', 'add a car ', 'Add car', 'Add cars', 'Add a new car', 'add-a-car-tab', 'Added cars'):
            tabs = [Sheet('Comparison'), Sheet('Cards'), Sheet(name)]
            self.assertIs(A.find_tab(tabs), tabs[2], name)
        self.assertIsNone(A.find_tab([Sheet('Comparison'), Sheet('Cards'), Sheet('How to edit')]))
        both = [Sheet('Add car'), Sheet('Add a car')]
        self.assertIs(A.find_tab(both), both[1])

    def test_names_in_one_cell(self):
        # pasting 'Brand | Model | ...' fills the first cell only; the cars below are typed across as usual
        self.assertEqual(self.read((' | '.join(self.NAMES), None, None), self.CAR), (self.READ, []))

    def test_names_typed_differently(self):
        self.assertEqual(self.read(('Make', 'model', 'YEAR', 'Trim', 'Body Style', 'CR reliability', 'Top picks', '# mine'),
                                   self.CAR + (63, 'yes', 'my own note'))[0]['2'],
                         dict(self.READ['2'], **{'CR reliability (0-100)': 63, 'Top pick': 'Yes'}))

    def test_missing_names_are_told(self):
        for rows in ([self.CAR], [self.CAR, self.CAR], [(None,), self.CAR], [('Car', 'Model', 'Year'), self.CAR]):
            read, (note,) = self.read(*rows)
            self.assertEqual(read, {})
            self.assertIn('no car on this tab was read', note)
            self.assertIn('Brand', note)

    def test_tab_being_set_up_says_nothing(self):
        for rows in ([], [(None, None)], [('Brand',)], [('Brand', 'Model', None)], [self.NAMES]):
            self.assertEqual(self.read(*rows), ({}, []), rows)

    def test_unused_column_is_told(self):
        read, (note,) = self.read(self.NAMES[:5] + ('MPG', 'Priced miles'), self.CAR + (36, 95000), extra=['Priced miles'])
        self.assertEqual(read['2']['Priced miles'], 95000)
        self.assertIn('"MPG"', note)
        self.assertEqual(self.read(self.NAMES[:5] + ('MPG',), self.CAR)[1], [])  # nothing typed in it yet

    def test_typed_values(self):
        for typed, want in (('hatchback', 'Hatchback'), ('4-door sedan', 'Sedan'), ('Sedan or hatchback', 'Sedan or hatchback'),
                            ('suv', 'SUV'), ('Hatch', 'Hatchback'), ('Pickup', 'Pickup')):
            self.assertEqual(A.body_style(typed), want)
        for typed, want in (('yes', 'Yes'), (True, 'Yes'), ('x', 'Yes'), ('no', None), (False, None)):
            self.assertEqual(self.read(self.NAMES, self.CAR + (None, typed))[0]['2']['Top pick'], want)
        self.assertEqual(self.read(self.NAMES, ('VW',) + self.CAR[1:])[0]['2']['Brand'], 'Volkswagen')


class ImportTheSheet(unittest.TestCase):
    """tools/import_sheet.py on a copy of the current data, with a stand-in for the downloaded sheet."""

    def gaps(self, *tabs):
        """The missing-data lines after an update from a sheet that holds today's cars plus these tabs."""
        rows, cards = json.load(open(S.ROWS)), [c for c in S.load_cards() if not c.get('added')]
        width = range(len(rows['1']))
        comparison = Sheet('Comparison', *(rows.get(str(n), [None for _ in width]) for n in range(1, max(map(int, rows)) + 1)))
        sheet = Sheet('Cards', [h for h, _ in S.CARD_COLUMNS], *([', '.join(map(str, c[k])) if k == 'csYears' else c[k] for _, k in S.CARD_COLUMNS] for c in cards))
        book = types.SimpleNamespace(load_workbook=lambda *a, **kw: types.SimpleNamespace(worksheets=[comparison, sheet, *tabs]))
        with tempfile.TemporaryDirectory() as d:
            shutil.copytree('data', os.path.join(d, 'data')); shutil.copytree('site', os.path.join(d, 'site'))
            os.chdir(d)
            try:
                with mock.patch.dict(sys.modules, openpyxl=book), mock.patch.object(import_sheet, 'fetch', side_effect=AssertionError('no photo changed')), \
                        contextlib.redirect_stdout(io.StringIO()):
                    import_sheet.main('sheet.xlsx')
                return json.load(open('data/added-rows.json')), [g for g in json.load(open('data/gaps.json')) if 'Add a car' in (g.get('tab') or g['car'])]
            finally:
                os.chdir(ROOT)

    def test_no_car_is_skipped_silently(self):
        car = ['Acme', 'Runabout', 2016, 'LX', 'Hatchback']  # made up, so it is never on the site or looked up
        self.assertEqual(self.gaps(), ({}, []))
        read, (told,) = self.gaps(Sheet('Add a car', A.KEYS, car))
        self.assertEqual(list(read), ['2'])
        self.assertEqual((told['tab'], told['row'], told['car']), ('Add a car', 2, '2016 Acme Runabout'))
        self.assertIn('waiting to be looked up', told['what'])
        read, (told,) = self.gaps(Sheet('Add a car', car))
        self.assertEqual((read, told['car']), ({}, 'Add a car tab'))
        self.assertIn('row 1 must hold the column names', told['what'])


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
