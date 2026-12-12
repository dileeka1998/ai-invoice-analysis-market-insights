from copy import deepcopy
import unittest

from docile.dataset import Field
from docile.evaluation.line_item_matching import get_lir_matches
from docile.evaluation.pcc import PCC, PCCSet
from docile.evaluation.pcc_field_matching import FieldMatching

from research.data.invoice_labels import AMOUNT, DESCRIPTION, PRICE
from research.data.shared_ocr import Word
from research.evaluation.analyze_eval04 import boundary_group, measure_lir
from research.evaluation.check_docile_scorer import as_docile_fields, fictional_rows


def field(bbox, row=0, label=DESCRIPTION, text='Bracket'):
    return Field.from_dict({
        'bbox': bbox, 'page': 0, 'line_item_id': row, 'fieldtype': label, 'text': text,
    })


class EvaluationErrorAnalysisTests(unittest.TestCase):
    def test_gold_coverage_by_fragments_is_separate_from_an_official_match(self):
        gold = field([0.10, 0.20, 0.40, 0.30])
        first = field([0.10, 0.20, 0.19, 0.30])
        second = field([0.20, 0.20, 0.40, 0.30])
        pcc = PCCSet([PCC(x, 0.25, 0) for x in (0.15, 0.25, 0.35)])
        matching = FieldMatching([(first, None), (second, None)], [gold])
        diagnostics, misses, fragments, _, _ = measure_lir(matching, [gold], pcc, [])
        self.assertEqual(diagnostics['row_agnostic_matches'], 0)
        self.assertEqual(misses[DESCRIPTION]['same_label_overlap_without_match'], 1)
        self.assertEqual(fragments['inner_fragments_cover_gold_pccs'], 1)

    def test_duplicate_footprints_keep_distinct_repeated_descriptions_separate(self):
        gold = field([0.10, 0.20, 0.40, 0.30])
        duplicate = field([0.12, 0.23, 0.39, 0.28], row=1)
        repeated = field([0.10, 0.40, 0.40, 0.50], row=2, text='BRACKET')
        cost_box = [0.70, 0.40, 0.80, 0.50]
        prices = [field(cost_box, label=label, row=2, text='10.00') for label in (PRICE, AMOUNT)]
        pcc = PCCSet([PCC(x, y, 0) for x, y in ((0.25, 0.25), (0.25, 0.45), (0.75, 0.45))])
        matching = FieldMatching([(gold, gold), (duplicate, None), (repeated, None),
                                  *((pred, None) for pred in prices)], [])
        _, _, _, stats, _ = measure_lir(matching, [gold], pcc, [])
        self.assertEqual(stats['duplicate_footprint_groups'], 1)
        self.assertEqual(stats['excess_unmatched_same_label_footprint'], 1)
        self.assertEqual(stats['repeated_description_text_at_distinct_locations'], 1)
        self.assertEqual(stats['price_and_amount_on_same_footprint'], 1)

    def test_correct_geometry_on_the_wrong_row_is_visible_in_the_counterfactual(self):
        record = fictional_rows()
        gold = as_docile_fields(record)
        revised = deepcopy(record)
        first, second = (row['fields'] for row in revised['predictions']['line_items'])
        first[1], second[1] = second[1], first[1]
        pcc = PCCSet([PCC((f.bbox.left + f.bbox.right) / 2, (f.bbox.top + f.bbox.bottom) / 2, f.page)
                      for f in gold])
        matching, _ = get_lir_matches(as_docile_fields(revised), gold, pcc, iou_threshold=1.0)
        diagnostics, misses, _, _, _ = measure_lir(matching, gold, pcc, [])
        self.assertEqual(diagnostics['row_aware_matches'], 2)
        self.assertEqual(diagnostics['row_agnostic_matches'], 4)
        self.assertEqual(sum(row['localized_without_row_constraint'] for row in misses.values()), 2)

    def test_boundary_exposure_checks_ocr_order_and_window_owner_independently(self):
        words = (
            Word('Steel', (0.12, 0.20, 0.18, 0.24)),
            Word('6', (0.70, 0.20, 0.75, 0.24)),
            Word('Bracket', (0.22, 0.20, 0.32, 0.24)),
        )
        gold = field([0.10, 0.19, 0.40, 0.30])
        self.assertEqual(boundary_group(gold, (words,), ([0, 0, 1],)), ('cross_owner', True))
        self.assertEqual(boundary_group(gold, (words,), ([0, 1, 0],)), ('single_owner', True))
        self.assertEqual(boundary_group(field([0, 0, 0.05, 0.05]), (words,), ([0, 0, 1],)),
                         ('no_aligned_words', False))


if __name__ == '__main__':
    unittest.main()
