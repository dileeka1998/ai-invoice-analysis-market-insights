"""Synthetic boundary and row checks. No private documents or checkpoints."""
from dataclasses import replace
from importlib.util import find_spec
from unittest import TestCase, skipUnless

from tools import docile_boundary_rows as rules

if find_spec('docile'):
    from docile.dataset import BBox, Field
    from docile.evaluation.pcc import PCC, PCCSet


def field(ft, row=0, y=.1, x=.2, text=None, page=0):
    return Field(bbox=BBox(x, y, x + .1, y + .01), page=page, fieldtype=ft,
                 score=.97, line_item_id=row, text=text)


@skipUnless(find_spec('docile'), 'Use the data environment.')
class DateTests(TestCase):
    def setUp(self):
        self.a = field(rules.DATE, text='01/02/20')
        self.b = field(rules.DATE, text='01/05/20', y=.12)
        self.pair = replace(self.a, bbox=self.a.bbox.union(self.b.bbox),
                            text=self.a.text + '\n' + self.b.text)
        self.pcc = PCCSet([PCC(.25, .105, 0), PCC(.25, .125, 0)])
        self.amount = field('line_item_amount_gross', x=.7)
        self.price = field('line_item_unit_price_net', x=.5)

    def variants(self, fs):
        return rules.date_variants(fs, {0: [self.b, self.a]}, self.pcc)

    def test_exact_coverage_row_zero_and_preserved_order(self):
        fs = [self.price, self.pair, self.amount]
        stacked, weekday, priced, actions = self.variants(fs)
        self.assertEqual(stacked, [self.price, self.a, self.b, self.amount])
        self.assertEqual(weekday, fs)
        self.assertEqual(priced, stacked)
        self.assertEqual(actions, {'stacked': 1, 'priced': 1})
        self.assertEqual(self.variants(priced)[2], priced)

    def test_price_and_amount_required_on_same_row_and_page(self):
        for price in [replace(self.price, line_item_id=2), replace(self.price, page=1),
                      replace(self.price, use_only_for_ap=True)]:
            fs = [self.amount, self.pair, price]
            stacked, _, priced, actions = self.variants(fs)
            self.assertEqual(priced, fs)
            self.assertEqual(len(stacked), 4)
            self.assertEqual(actions, {'stacked': 1})

    def test_reject_mismatch_duplicate_and_unaccounted_ocr(self):
        for fs in [[replace(self.pair, text='01/03/20\n01/05/20')], [self.pair, self.a],
                   [replace(self.pair, use_only_for_ap=True)]]:
            self.assertEqual(self.variants(fs)[0], fs)
        self.pcc = PCCSet([PCC(.25, y, 0) for y in (.105, .115, .125)])
        self.assertEqual(self.variants([self.pair])[0], [self.pair])

    def test_weekday_requires_unambiguous_prefix(self):
        prefix = replace(self.a, text='Mo,', bbox=BBox(.16, .1, .195, .11))
        pcc = PCCSet([PCC(.17, .105, 0), PCC(.25, .105, 0)])
        def weekday(prefixes):
            return rules.date_variants([self.a], {0: prefixes}, pcc)[1]
        self.assertEqual(weekday([prefix])[0].text, 'Mo, 01/02/20')
        self.assertEqual(weekday([prefix, prefix]), [self.a])
        self.assertEqual(weekday([replace(prefix, text='net')]), [self.a])


@skipUnless(find_spec('docile'), 'Use the data environment.')
class PairTests(TestCase):
    def setUp(self):
        self.a = field('line_item_quantity')
        self.b = field('line_item_amount_gross', row=1, x=.6)
        self.high = [10.] + [0.] * (len(rules.FEATURES) - 1)
        self.low = [-v for v in self.high]

    def test_features_ignore_identifiers_and_text(self):
        self.assertEqual(rules.features(self.a, self.b),
                         rules.features(replace(self.b, text='123', line_item_id=72), self.a))

    def test_only_unambiguous_complementary_merges(self):
        joined, changes = rules.regroup([self.a, self.b], self.high)
        self.assertEqual(joined, [self.a, replace(self.b, line_item_id=0)])
        self.assertEqual(changes, {'merge': 1})
        for fs in [[self.a, replace(self.b, page=1)], [self.a, replace(self.b, fieldtype=self.a.fieldtype)],
                   [self.a, self.b, field(rules.DESCRIPTION, row=2)]]:
            self.assertEqual(rules.regroup(fs, self.high), (fs, {}))

    def test_split_repeated_fields_and_protect_date_pairs(self):
        fs = [self.a, field(self.a.fieldtype, y=.13)]
        repaired, changes = rules.regroup(fs, self.low)
        self.assertEqual(changes, {'split': 1})
        self.assertEqual(repaired[1], replace(fs[1], line_item_id=1))
        dates = [replace(f, fieldtype=rules.DATE) for f in fs]
        self.assertEqual(rules.regroup(fs + dates, self.low), (fs + dates, {}))
        self.assertEqual(rules.regroup(fs, self.high), (fs, {}))

    def test_fit_both_classes_and_reject_one_class(self):
        row = [self.a, replace(self.b, line_item_id=0)]
        with self.assertRaises(ValueError):
            rules.fit([row])
        doc = row + [replace(self.b, bbox=replace(self.b.bbox, top=.13, bottom=.14))]
        result = rules.fit([doc] * 10)
        self.assertEqual((result['positive_pairs'], result['pairs']), (10, 30))
        weights = result['weights']
        self.assertGreater(rules.probability(*row, weights), rules.probability(self.a, doc[-1], weights))
