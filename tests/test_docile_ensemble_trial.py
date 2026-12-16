"""Offline ensemble and split checks. No predictions, weights or annotations required."""
from dataclasses import dataclass, replace
from unittest import TestCase

from tools.docile_ensemble_trial import (
    QTY, UNIT, check_split, cohorts, ensemble, split_units, supported_units,
)


@dataclass(frozen=True)
class Box:
    left: float = 0
    top: float = .1
    right: float = .7
    bottom: float = .2

    def to_tuple(self):
        return self.left, self.top, self.right, self.bottom


@dataclass(frozen=True)
class Prediction:
    fieldtype: str = QTY
    bbox: Box = Box()
    text: str = '30SPOTS'
    line_item_id: int = 0
    page: int = 1
    score: float = .98
    use_only_for_ap: bool = False


class Centers:
    def get_covered_pccs(self, box, page):
        return {x for x in (.1, .4) if box.left <= x <= box.right}


class EnsembleTests(TestCase):
    def test_inclusive_threshold_and_missing_score(self):
        low = Prediction(score=.989999)
        high = Prediction(score=.99)
        missing = Prediction(score=None)
        self.assertEqual(ensemble([low, high, missing], [], Centers()), [high])

    def test_exact_nonempty_centers_type_page_ignore_row(self):
        f = Prediction()
        ally = replace(f, line_item_id=72, bbox=Box(right=.6))
        self.assertIs(ensemble([f], [ally], Centers())[0], f)
        for other in [replace(ally, page=0), replace(ally, fieldtype=UNIT), replace(ally, bbox=Box(right=.2))]:
            self.assertEqual(ensemble([f], [other], Centers()), [])
        empty = replace(f, bbox=Box(left=.5))
        self.assertEqual(ensemble([empty], [empty], Centers()), [])

    def test_split_preserves_metadata_and_geometry(self):
        source = Prediction(fieldtype=UNIT, text='30Spots')
        (n, u), changes = split_units([source])
        self.assertEqual(changes, {'spots': 1})
        self.assertEqual((n.text, u.text, n.fieldtype, u.fieldtype), ('30', 'Spots', QTY, UNIT))
        self.assertAlmostEqual(n.bbox.right, .2)
        self.assertEqual(n.bbox.right, u.bbox.left)
        self.assertEqual(n, replace(source, text='30', fieldtype=QTY, bbox=Box(right=n.bbox.right)))
        self.assertEqual(u, replace(source, text='Spots', bbox=Box(left=n.bbox.right)))
        self.assertEqual(split_units([n, u]), ([n, u], {}))

    def test_no_unrelated_or_invalid_splits(self):
        fs = [Prediction(text=s) for s in ('SPOTS', '12SPOTS3', '', None, 'ID3spots', '3kg')]
        fs.extend([Prediction(fieldtype='line_item_code'), Prediction(use_only_for_ap=True),
                   Prediction(bbox=Box(right=0))])
        self.assertEqual(split_units(fs), (fs, {}))

    def test_extension_is_opt_in_and_preserves_spots(self):
        fs = [Prediction(), Prediction(text='10.5HR'), Prediction(text='1XYZ')]
        self.assertEqual(split_units(fs)[1], {'spots': 1})
        extended, edits = split_units(fs, {'hr'})
        self.assertEqual(edits, {'spots': 1, 'hr': 1})
        self.assertEqual([x.text for x in extended], ['30', 'SPOTS', '10.5', 'HR', '1XYZ'])

    def test_fitting_support_requires_both_thresholds(self):
        def ann(cluster, text, n, ft=UNIT):
            return {'metadata': {'cluster_id': cluster},
                    'line_item_extractions': [{'fieldtype': ft, 'text': text}] * n}
        data = [ann(1, ' EA ', 3), ann(2, 'ea', 2), ann(1, 'x', 9), ann(2, 'x', 3, QTY),
                ann(1, 'kg', 2), ann(2, 'kg', 2), ann(1, 'spots', 9), ann(2, 'spots', 9)]
        self.assertEqual(supported_units(data), {'ea': {'examples': 5, 'layouts': 2}})

    def test_split_overlap_missing_and_extra_predictions(self):
        val = {'v': []}
        check_split(['v'], ['t'], val, val)
        for fitting, a, b in [(['v'], val, val), (['t'], {}, val), (['t'], val, {'v': [], 'other': []})]:
            with self.assertRaises(ValueError):
                check_split(['v'], fitting, a, b)

    def test_cohort_membership_and_sensitivity(self):
        layouts = {'a': 930, 'b': 938, 'c': 3}
        plan = {'zero': ['b', 'c'], 'strict': ['c'], 'holdout_layouts': {'b': 938, 'c': 3}}
        groups = cohorts(list(layouts), layouts, plan)
        self.assertEqual(groups['without_spots_layout'], ['b', 'c'])
        self.assertEqual(groups['zero_excluding_schedule'], ['c'])
        self.assertEqual(groups['familiar'], ['a'])
        for change in [dict(strict=['a']), dict(zero=['b', 'b', 'c']), dict(holdout_layouts={})]:
            with self.assertRaises(ValueError):
                cohorts(list(layouts), layouts, {**plan, **change})
