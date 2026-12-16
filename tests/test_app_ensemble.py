"""App-level tests with fictional OCR, no network or checkpoint required."""
import hashlib
import importlib.util
import unittest
from dataclasses import replace
from time import monotonic
from unittest.mock import patch

from research.data.shared_ocr import SharedOCR, Word
from services.extraction.ensemble import append_rows, fuse_page
from services.extraction.ocr import InvalidDocument
from services.extraction.repository import ClaimedJob
from services.extraction.worker import run_job

JOB = ClaimedJob('upload', 'image/png', hashlib.sha256(b'image').hexdigest(), b'image')
OCR = SharedOCR(((Word('Sample', (.1, .1, .2, .2)),),), 'a' * 64)


class ComparisonTests(unittest.TestCase):
    def test_comparison_has_one_review_target_and_shared_input(self):
        seen = []

        def method(job, deadline, version, name, ocr):
            seen.append(ocr)
            return {'method': {'name': name}}, {'pipeline': name, 'lineItems': []}

        methods = {name: name for name in ('ocr-rules', 'layoutlmv3', 'ensemble')}
        with patch('services.extraction.worker.read_upload', return_value=OCR) as read, \
                patch('services.extraction.worker.run_method', side_effect=method):
            raw, saved, others = run_job(replace(JOB, pipeline='layoutlmv3', compare=True),
                                         monotonic() + 10, 'test', 'ensemble', methods)
        read.assert_called_once()
        self.assertEqual(seen, [OCR] * 3)
        self.assertEqual(raw['method']['name'], saved['pipeline'])
        self.assertEqual(saved['pipeline'], 'layoutlmv3')
        self.assertEqual(set(others), {'ocr-rules', 'ensemble'})
        self.assertEqual(len(saved['comparison']), 3)
        self.assertTrue(all(s['metrics']['peakRssBytes'] > 0 for s in saved['comparison']))
        self.assertTrue(all('comparison' not in s for s in saved['comparison']))

    def test_disabled_method_cannot_silently_fall_back(self):
        for job in (replace(JOB, pipeline='ensemble'), replace(JOB, compare=True)):
            with self.assertRaises(InvalidDocument):
                run_job(job, monotonic() + 10, 'test', 'ocr-rules', {'ocr-rules': None})

    @unittest.skipUnless(importlib.util.find_spec('docile'), 'requires the offline DocILE scorer')
    def test_agreement_and_unique_rows_with_source_text(self):
        from docile.dataset import BBox, Field
        words = [Field(text='7SPOTS', bbox=BBox(.1, .1, .4, .2), page=0)]
        candidate = dict(words[0].to_dict(), fieldtype='line_item_quantity', line_item_id=1, score=.8)
        self.assertFalse(fuse_page(words, [candidate], []))
        result = fuse_page(words, [candidate], [candidate])
        self.assertEqual([f.text for f in result], ['7', 'SPOTS'])
        self.assertEqual(fuse_page(words, [dict(candidate, score=.99)], []),
                         [replace(f, score=.99) for f in result])
        rows = []
        for page in (0, 1):
            append_rows(rows, result, page)
        self.assertEqual([row['line_item_id'] for row in rows], [0, 1])
        fields = [f for row in rows for f in row['fields']]
        self.assertEqual(len(set(f['field_id'] for f in fields)), 4)
        self.assertEqual([f['source']['page_index'] for f in fields], [0, 0, 1, 1])
