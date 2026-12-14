import unittest

from research.data.invoice_labels import AMOUNT
from research.data.shared_ocr import SharedOCR, Word
from research.model.layoutlmv3_output import Span, assemble_predictions
from research.model.layoutlmv3_targets import FIELD_TYPES
from tools.invoice_benchmark.export_ipp import export_record
from tools.invoice_benchmark.trace_reviewed_amounts import trace_span


class ReviewedAmountTraceTests(unittest.TestCase):
    def test_tracks_exact_amount_span_blocked_by_competing_export_fields(self):
        price = Word('10.00', (.60, .30, .65, .32))
        total = Word('40.00', (.82, .30, .87, .32))
        ocr = SharedOCR(((price, total),), 'test')
        spans = [Span(AMOUNT, 0, (word,), .9) for word in (price, total)]
        grouped = assemble_predictions(spans)['line_items']
        record = {'headerFields': [], 'lineItems': [{'fields': [
            {'label': AMOUNT, 'value': word.text, 'source': {'pageIndex': 0, 'bbox': list(word.bbox)}}
            for word in (price, total)
        ]}]}
        reviewed = {'line': 1, 'page': 0, 'printed': total.text, 'bbox': list(total.bbox), 'word_indices': [1]}
        probabilities = {0: [[(.01, .98, .01)] * len(FIELD_TYPES) for _ in range(2)]}
        traced = trace_span(reviewed, ocr, probabilities, spans, grouped, grouped, record, export_record(record))
        self.assertTrue(traced['exact_reconciled_field'])
        self.assertFalse(traced['amount_exported_at_source'])
        self.assertTrue(traced['blocked_by_competing_amount_values'])
        self.assertEqual(traced['winning_tags'], 'B')
