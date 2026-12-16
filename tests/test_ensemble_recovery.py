"""Fictional numbered tables and job routing, without loading model weights."""
from copy import deepcopy
from dataclasses import replace
import hashlib
from io import BytesIO
from time import monotonic
import unittest
from unittest.mock import patch

from PIL import Image

from research.data.invoice_labels import AMOUNT, DESCRIPTION, PRICE, QUANTITY
from research.data.shared_ocr import SharedOCR, Word
from services.extraction import ensemble_recovery as recovery
from services.extraction.ocr import ExtractionDeadline, InvalidDocument
from services.extraction.repository import ClaimedJob
from services.extraction.worker import run_job


def word(value, x, y):
    return Word(value, (x, y, x + .04, y + .012))


class RecoveryTest(unittest.TestCase):
    def setUp(self):
        with Image.new('RGB', (100, 100)) as image, BytesIO() as buf:
            image.save(buf, 'PNG')
            data = buf.getvalue()
        self.job = ClaimedJob('demo', 'image/png', hashlib.sha256(data).hexdigest(), data, 'ensemble-plus')
        ys = (.3, .37, .44, .51)
        self.located = tuple(word(label, x, .25) for label, x in
                             [('ID', .08), ('Description', .25), ('Qty', .46), ('Price', .60), ('Total', .80)])
        self.located += tuple(word(str(i), .08, y) for i, y in enumerate(ys, 1))
        self.ocr = SharedOCR((tuple(w for q, y in enumerate(ys, 1)
                                    for w in (word('20', .60, y), word(str(20 * q), .80, y))),), 'test')
        self.crops = {DESCRIPTION: tuple(w for y in ys for w in
                                         (word('Sample', .25, y - .004), word('part', .25, y + .02))),
                      QUANTITY: tuple(word(str(i), .46, y) for i, y in enumerate(ys, 1))}
        self.original = {'pipeline': 'ensemble', 'headerFields': [], 'lineItems': [
            {'id': 0, 'fields': [{'label': 'line_item_code', 'value': '40',
                                   'source': {'pageIndex': 0, 'bbox': [.80, .37, .84, .382]}}]}]}
        self.footer = (word('Total', .68, .60), word('200', .80, .60))
        self.layout = []

    def retry(self):
        before = deepcopy(self.original)
        with (patch.object(recovery, 'ocr_tsv', return_value=b''),
              patch.object(recovery, 'words_from_tsv', side_effect=[self.located, self.footer]),
              patch.object(recovery, '_crop_words', side_effect=lambda _, col, *args: self.crops[col.label])):
            result = recovery.enhance(self.job, self.ocr, self.original, self.layout, monotonic() + 30)
        self.assertEqual(before, self.original)
        return result

    def test_recovers_wrapped_cells_with_sources_and_a_printed_total(self):
        result = self.retry()
        self.assertEqual(result['tableRecovery'], 'recovered')
        self.assertEqual(len(result['lineItems']), 4)
        self.assertEqual(result['headerFields'][0]['value'], '200')
        for i, row in enumerate(result['lineItems'], 1):
            self.assertEqual(row['provenance'], 'ensemble_table')
            fields = {f['label']: f for f in row['fields']}
            self.assertEqual(fields[QUANTITY]['value'], str(i))
            self.assertEqual(fields[DESCRIPTION]['value'], 'Sample part')
            self.assertEqual(fields[AMOUNT]['value'], str(20 * i))
            self.assertEqual(fields[QUANTITY]['source']['bbox'], list(self.crops[QUANTITY][i - 1].bbox))

    def test_no_invented_values_or_partial_replacement(self):
        self.footer = ()
        self.assertEqual(self.retry()['headerFields'], [])
        self.crops[QUANTITY] = self.crops[QUANTITY][:-1]
        self.assertEqual(self.retry()['lineItems'], self.original['lineItems'])
        self.crops[QUANTITY] += (word('3', .46, .51),)
        self.assertEqual(self.retry()['tableRecovery'], 'conflict')

    def test_layout_only_requires_the_correct_cell_score_and_arithmetic(self):
        self.crops[QUANTITY] = self.crops[QUANTITY][:-1]
        f = {'fieldtype': QUANTITY, 'text': '4', 'source': {'bbox': [.46, .51, .50, .522]},
             'confidence': {'value': .999, 'score_type': 'probability'}}
        self.layout = [{'fields': [f]}]
        self.assertEqual(self.retry()['lineItems'][-1]['fields'][2]['confidence'], f['confidence'])
        f['text'] = '5'
        self.assertEqual(self.retry()['tableRecovery'], 'conflict')
        f['text'] = '4'
        f['confidence']['value'] = .98
        self.assertEqual(self.retry()['tableRecovery'], 'conflict')
        f['confidence']['value'] = .999
        f['source']['bbox'] = [.60, .51, .64, .522]
        self.assertEqual(self.retry()['tableRecovery'], 'conflict')

    def test_duplicate_or_missing_anchor_and_multiple_headers_decline(self):
        original = self.located
        for replacement in (word('3', .08, .51), word('5', .08, .51)):
            self.located = original[:-1] + (replacement,)
            self.assertEqual(self.retry()['tableRecovery'], 'unavailable')
        self.located = original + tuple(word(w.text, w.bbox[0], .75) for w in original[:5])
        self.assertEqual(self.retry()['tableRecovery'], 'unavailable')

    def test_header_and_anchors_can_come_from_different_passes_but_must_align(self):
        header, ids = self.located[:5], self.located[5:]
        self.ocr = SharedOCR((self.ocr.pages[0] + ids,), 'test')
        self.located = header
        self.assertEqual(self.retry()['tableRecovery'], 'recovered')
        self.located += (word('4', .08, .37),)
        self.assertEqual(self.retry()['tableRecovery'], 'unavailable')

    def test_disagreeing_header_is_never_overwritten(self):
        self.original['headerFields'] = [{'label': 'amount_total_gross', 'value': '210'}]
        result = self.retry()
        self.assertEqual(result['tableRecovery'], 'total-mismatch')
        self.assertEqual(result['headerFields'], self.original['headerFields'])

    def test_complete_rows_multipage_and_timeout_are_safe(self):
        complete = self.retry()
        with patch.object(recovery, 'ocr_tsv', side_effect=ExtractionDeadline) as read:
            late = monotonic() + 30
            for ocr, record, deadline, expected in (
                (self.ocr, complete, late, 'unchanged'),
                (replace(self.ocr, pages=self.ocr.pages * 2), self.original, late, 'unavailable'),
                (self.ocr, self.original, monotonic(), 'unavailable'),
                (self.ocr, self.original, late, 'unavailable'),
            ):
                result = recovery.enhance(self.job, ocr, record, [], deadline)
                self.assertEqual(result['tableRecovery'], expected)
                self.assertEqual(result['lineItems'], record['lineItems'])
            read.assert_called_once()

    def test_compare_shares_one_inference_and_keeps_raw_ensemble(self):
        def run(job, deadline, version, extractor, ocr):
            name = extractor() if callable(extractor) else extractor
            return {'method': {'name': name}}, {**self.original, 'pipeline': name}

        methods = {'ocr-rules': 'ocr-rules', 'layoutlmv3': 'layoutlmv3',
                   'ensemble': lambda layout_candidates: 'ensemble'}
        with (patch('services.extraction.worker.run_method', side_effect=run) as method,
              patch('services.extraction.worker.read_upload', return_value=self.ocr),
              patch.object(recovery, 'ocr_tsv', side_effect=ExtractionDeadline)):
            raw, record, other = run_job(replace(self.job, compare=True), monotonic() + 30, 'test', 'ensemble', methods)
            self.assertEqual(method.call_count, 3)
            self.assertEqual([r['pipeline'] for r in record['comparison']], [*methods, 'ensemble-plus'])
            self.assertEqual(record['pipeline'], 'ensemble-plus')
            self.assertNotIn('tableRecovery', record['comparison'][2])
            self.assertEqual(raw['method']['name'], 'ensemble')
            self.assertEqual(set(other), {'ocr-rules', 'layoutlmv3'})
            _, standalone, other = run_job(self.job, monotonic() + 30, 'test', 'ensemble', methods)
            self.assertNotIn('comparison', standalone)
            self.assertFalse(other)
            with self.assertRaises(InvalidDocument):
                run_job(self.job, monotonic() + 30, 'test', 'ocr-rules', {'ocr-rules': None})
