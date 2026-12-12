import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from contracts.validate import validate_extraction
from research.evaluation import freeze_experiment
from research.evaluation.prediction_policy import evaluation_view

EXAMPLES = Path(__file__).resolve().parents[1] / 'contracts' / 'examples'


class EvaluationFreezeTests(unittest.TestCase):
    def test_cutoff_preserves_raw_source_and_row_identity(self):
        raw = json.loads((EXAMPLES / 'extraction.layoutlmv3.completed.json').read_bytes())
        first = raw['predictions']['line_items'][0]
        first['fields'][0]['confidence']['value'] = 0.5
        view = validate_extraction(evaluation_view(raw, 0.92, 0.9))
        self.assertEqual(view['predictions']['header_fields'], [])
        row, = view['predictions']['line_items']
        self.assertEqual(row['line_item_id'], first['line_item_id'])
        self.assertEqual(row['fields'], first['fields'][1:])
        self.assertTrue(raw['predictions']['header_fields'])
        self.assertEqual(first['fields'][0]['confidence']['value'], 0.5)

    def test_filtered_empty_completion_remains_valid(self):
        raw = json.loads((EXAMPLES / 'extraction.layoutlmv3.completed.json').read_bytes())
        view = validate_extraction(evaluation_view(raw, 1.0, 1.0))
        self.assertEqual(view['predictions'], {'header_fields': [], 'line_items': []})
        self.assertIn('NO_FIELDS_FOUND', [warning['code'] for warning in view['processing']['warnings']])

    def test_freeze_is_write_once_and_detects_manifest_edits(self):
        with TemporaryDirectory() as folder:
            destination = Path(folder) / 'freeze'
            with patch.object(freeze_experiment, 'OUTPUT', destination):
                freeze_experiment.publish({'schema': 'eval01-freeze-v1'})
                with self.assertRaisesRegex(ValueError, 'already has a frozen manifest'):
                    freeze_experiment.publish({'schema': 'changed'})
                (destination / 'manifest.json').write_text('{}', encoding='utf-8')
                with self.assertRaisesRegex(ValueError, 'modified after publication'):
                    freeze_experiment.verify()
