import unittest

from research.data.shared_ocr import SharedOCR, Word
from tools.invoice_benchmark.amount_audit import amount_audit
from tools.invoice_benchmark.export_ipp import amount


class InvoiceAmountAuditTests(unittest.TestCase):
    def test_distinguishes_export_model_ocr_and_missing_amounts(self):
        ocr = SharedOCR(((Word('12', (.50, .20, .53, .22)), Word('345,67', (.54, .20, .61, .22))),), 'a' * 64)
        expected = {'document_type': 'invoice', 'lines': [
            {'amount': 17}, {'amount': 83}, {'amount': 12345.67}, {'amount': 200},
        ]}
        raw = {'predictions': {'line_items': [{'fields': [
            {'fieldtype': 'line_item_amount_gross', 'text': '83.00'},
            {'fieldtype': 'line_item_amount_gross', 'text': '2.99'},
            {'fieldtype': 'line_item_amount_gross', 'text': 'invalid'},
        ]}]}}
        exported = {'line_items': [{'amount': 17}]}
        result = amount_audit(expected, ocr, raw, exported, amount)
        self.assertEqual(result['stages'], {
            'amount_exported': 1,
            'model_amount_missing_from_export': 1,
            'ocr_amount_without_matching_model_amount': 1,
            'amount_not_seen_in_ocr': 1,
        })
        self.assertEqual(result['unparseable_model_amount_fields'], 1)
        self.assertEqual(result['missing_amounts_in_conflicting_rows'], 1)
