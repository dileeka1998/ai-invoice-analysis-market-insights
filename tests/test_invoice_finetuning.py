import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.evaluation.score_invoice_model import prediction_ids
from research.model.train_invoice_model import ordered_ids


class FineTuningRunTests(unittest.TestCase):
    def test_candidate_order_uses_fixed_seed_and_is_independent_of_manifest_order(self):
        ids = [f'fictional-{index}' for index in range(12)]
        forward = ordered_ids(ids, 20261208)
        self.assertEqual(forward, ordered_ids(list(reversed(ids)), 20261208))
        self.assertCountEqual(forward, ids)
        self.assertNotEqual(forward, ordered_ids(ids, 20261209))

    def test_scoring_checks_membership_and_prediction_files_before_loading_gold(self):
        with TemporaryDirectory() as temporary:
            directory = Path(temporary)
            manifest = directory / 'tuning_ids.json'
            extractions = directory / 'extractions'
            extractions.mkdir()
            manifest.write_text(json.dumps(['fitting']), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'stay in the tuning split'):
                prediction_ids(directory, ['tuning'], 1)

            manifest.write_text(json.dumps(['tuning']), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'do not match'):
                prediction_ids(directory, ['tuning'], 1)
            (extractions / 'tuning.json').write_text('{}', encoding='utf-8')
            self.assertEqual(prediction_ids(directory, ['tuning'], 1), ['tuning'])
