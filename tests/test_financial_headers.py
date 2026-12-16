from types import SimpleNamespace
import unittest

from research.data.shared_ocr import SharedOCR, Word
from services.extraction.predictions import extract, initial_record


def record(lines):
    words = []
    for index, (top, columns) in enumerate(lines):
        for x, text in columns:
            words.append(Word(text, (x, top, x + .015 * len(text), top + .015), index))
    ocr = SharedOCR((tuple(words),), 'b' * 64)
    job = SimpleNamespace(id='financial-demo', sha256='a' * 64, media_type='image/jpeg')
    return initial_record(extract(job, 0, 'test', ocr=ocr), ocr)


class FinancialHeaderTests(unittest.TestCase):
    def test_reads_footer_and_source_amounts_above_halfway_down_a_short_invoice(self):
        fields = {field['label']: field for field in record([
            (.26, [(.54, 'Subtotal'), (.82, 'ZAR'), (.88, '120.00')]),
            (.29, [(.54, 'VAT'), (.61, '15%'), (.82, 'ZAR'), (.88, '18.00')]),
            (.32, [(.54, 'TOTAL'), (.82, 'ZAR'), (.88, '138.00')]),
            (.35, [(.49, 'Amount due'), (.88, '130.00')]),
        ])['headerFields']}
        self.assertEqual(fields['amount_total_net']['value'], 'ZAR 120.00')
        self.assertEqual(fields['amount_total_tax']['printedLabel'], 'VAT 15%')
        self.assertEqual(fields['amount_total_gross']['value'], 'ZAR 138.00')
        self.assertEqual(fields['invoice_currency']['value'], 'ZAR')
        self.assertEqual(fields['invoice_currency']['source']['bbox'], [.82, .26, .865, .275])
        self.assertEqual(fields['amount_due']['value'], '130.00')

    def test_total_without_a_subtotal_keeps_processing(self):
        fields = {field['label'] for field in record([
            (.32, [(.54, 'TOTAL'), (.83, '138.00')]),
        ])['headerFields']}
        self.assertNotIn('amount_total_gross', fields)
        self.assertNotIn('amount_total_net', fields)

    def test_ignores_a_bare_dollar_symbol_and_conflicting_tax_rows(self):
        fields = {field['label'] for field in record([
            (.40, [(.50, 'Subtotal'), (.83, '$120.00')]),
            (.43, [(.50, 'GST'), (.83, '$6.00')]),
            (.46, [(.50, 'PST'), (.83, '$8.00')]),
            (.49, [(.50, 'TOTAL'), (.83, '$134.00')]),
        ])['headerFields']}
        self.assertNotIn('invoice_currency', fields)
        self.assertNotIn('amount_total_tax', fields)
        self.assertIn('amount_total_gross', fields)

    def test_explicit_currency_links_the_code_with_other_text_on_the_row(self):
        fields = {field['label']: field for field in record([
            (.14, [(.06, 'Tax ID:'), (.18, '12345'), (.67, 'Currency:'), (.90, 'USD')]),
            (.62, [(.54, 'TOTAL'), (.83, 'US$120.00')]),
        ])['headerFields']}
        self.assertEqual(fields['invoice_currency']['value'], 'USD')
        self.assertEqual(fields['invoice_currency']['printedLabel'], 'Currency:')
        self.assertEqual(fields['invoice_currency']['source']['bbox'][0], .90)
