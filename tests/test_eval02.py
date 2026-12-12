import unittest
from types import SimpleNamespace

from docile.evaluation.line_item_matching import get_lir_matches
from docile.evaluation.pcc import PCC, PCCSet

from contracts.validate import validate_extraction
from research.evaluation.check_docile_scorer import as_docile_fields, fictional_rows, verify
from research.evaluation.eval02_worker import empty_predictions, extraction, issue
from research.evaluation.freeze_experiment import BUDGET, FINAL_SPLITS
from research.evaluation.run_eval02 import METHODS, schedule
from research.evaluation.score_eval02 import checked_view, nearest_rank


SETTINGS = {'revision': 'base02-invoice-rules-v1', 'cutoffs': {'KILE': 0, 'LIR': 0}}


class ReservedEvaluationTests(unittest.TestCase):
    def test_official_matcher_penalizes_wrong_rows_and_keeps_empty_failures(self):
        results = verify()
        self.assertEqual(results['wrong_row']['TP'], 2)
        self.assertEqual(results['failed_empty']['FN'], 4)

    def test_worker_failure_contributes_empty_predictions(self):
        failed = extraction(
            'test-doc', 'test-run', 'rules', SETTINGS,
            empty_predictions(), [issue('DOCUMENT_TIMEOUT', 'Test timeout.')],
        )
        self.assertIsNone(failed['document']['page_count'])
        document = SimpleNamespace(annotation=SimpleNamespace(page_count=2))
        view = checked_view(failed, document, SETTINGS, 'rules')
        self.assertEqual(view['document']['page_count'], 2)
        self.assertEqual(view['processing']['status'], 'failed')
        self.assertEqual(as_docile_fields(view), [])
        self.assertIsNone(failed['document']['page_count'])

    def test_partial_job_preserves_completed_page_and_counts_missing_page(self):
        rows = fictional_rows()['predictions']['line_items']
        other_page = rows[1]
        for field in other_page['fields']:
            field['source']['page_index'] = 1
        record = validate_extraction(extraction(
            'test-doc', 'test-run', 'rules', SETTINGS,
            {'header_fields': [], 'line_items': rows[:1]},
            [issue('PAGE_EXTRACTION_FAILED', 'Test page failure.', 1)],
            ['completed', 'failed'], 'a' * 64, 'b' * 64,
        ))
        view = checked_view(record, None, SETTINGS, 'rules')
        gold = as_docile_fields({
            **record,
            'processing': {'status': 'completed', 'errors': [], 'warnings': []},
            'predictions': {'line_items': rows, 'header_fields': []},
            'document': {**record['document'], 'pages': [
                {'page_index': page, 'status': 'completed'} for page in range(2)
            ]},
        })
        centres = PCCSet([
            PCC((field.bbox.left + field.bbox.right) / 2,
                (field.bbox.top + field.bbox.bottom) / 2, field.page)
            for field in gold
        ])
        matching, _ = get_lir_matches(as_docile_fields(view), gold, centres, iou_threshold=1.0)
        self.assertEqual(view['processing']['status'], 'partial')
        self.assertEqual(len(matching.matches), 2)
        self.assertEqual(len(matching.false_negatives), 2)

    def test_frozen_repetition_schedule_and_nearest_rank(self):
        primary, secondary = FINAL_SPLITS
        jobs = list(schedule({primary: ['a', 'b'], secondary: ['c']}, BUDGET))
        self.assertEqual(jobs, [
            (primary, repetition, method) for repetition in (1, 2, 3) for method in METHODS
        ] + [(secondary, 1, method) for method in METHODS])
        self.assertEqual(nearest_rank([4, 1, 3, 2], 0.50), 2)
        self.assertEqual(nearest_rank([4, 1, 3, 2], 0.95), 4)
        self.assertIsNone(nearest_rank([], 0.95))


if __name__ == '__main__':
    unittest.main()
