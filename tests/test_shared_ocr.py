import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.data.run_layoutlmv3_pilot import label_words, predict_fields
from research.data.shared_ocr import fitting_pilot_ids, load_ocr


class SharedOCRTests(unittest.TestCase):
    def test_reading_order_original_geometry_and_input_fingerprint(self):
        def word(text, x):
            return {
                'value': text,
                'geometry': [[x, 0.1], [x + 0.05, 0.2]],
                'snapped_geometry': [[0.01, 0.02], [0.03, 0.04]],
            }

        payload = json.dumps({
            'pages': [{'page_idx': 0, 'blocks': [{'lines': [
                {'words': [word('DEMO', 0.15), word(' ', 0.25), word('01', 0.35)]},
                {'words': [word('total', 0.55)]},
            ]}]}],
        }).encode()
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'ocr.json'
            path.write_bytes(payload)
            result = load_ocr(path)

        self.assertEqual(result.input_sha256, hashlib.sha256(payload).hexdigest())
        words = result.pages[0]
        self.assertEqual([word.text for word in words], ['DEMO', '01', 'total'])
        self.assertEqual([word.line_index for word in words], [0, 0, 1])
        self.assertEqual(words[0].layoutlm_box, [150, 100, 200, 200])

        labels = label_words(words, [
            {'fieldtype': 'document_id', 'page': 0, 'bbox': [0.1, 0.1, 0.45, 0.25]},
            {'fieldtype': 'document_id', 'page': 1, 'bbox': [0.5, 0.1, 0.8, 0.25]},
        ])
        self.assertEqual(labels, [1, 1, 0])
        fields = predict_fields(words, [None, 0, 0, 1, 2, None], [
            (0.1, 0.9), (0.2, 0.8), (0.9, 0.1), (0.3, 0.7), (0.9, 0.1), (0.1, 0.9),
        ])
        self.assertEqual(len(fields), 1)
        self.assertEqual(fields[0]['text'], 'DEMO 01')
        self.assertAlmostEqual(fields[0]['source']['bbox'][2], 0.4)
        self.assertEqual(fields[0]['confidence']['value'], 0.7)

    def test_excluded_document_cannot_pass_fitting_guard(self):
        for excluded in ['invoice_tuning_ids', 'reserved_validation_ids']:
            with self.subTest(excluded=excluded), TemporaryDirectory() as directory:
                root = Path(directory)
                manifests = root / 'manifests'
                manifests.mkdir()
                for name, ids in {
                    'pilot_ids': ['demo'],
                    'released_train_ids': ['demo'],
                    'invoice_fit_ids': ['demo'],
                    'invoice_tuning_ids': [],
                    'reserved_validation_ids': [],
                }.items():
                    (manifests / f'{name}.json').write_text(
                        json.dumps(['demo'] if name == excluded else ids), encoding='utf-8',
                    )
                with self.assertRaisesRegex(ValueError, 'fitting-only'):
                    fitting_pilot_ids(root)
