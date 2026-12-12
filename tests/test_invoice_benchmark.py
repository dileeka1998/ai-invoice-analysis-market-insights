from types import SimpleNamespace
import unittest
from unittest.mock import patch

import pymupdf

from research.data.invoice_labels import AMOUNT, DESCRIPTION
from tools.invoice_benchmark.corpus import _cases_by_split
from tools.invoice_benchmark.fallback import reconcile_page, target_pages
from tools.invoice_benchmark.native_pdf import recover
from tools.invoice_benchmark.paddle_candidate import table_records
from tools.invoice_benchmark.scoring import date, score_headers, score_rows


class InvoiceBenchmarkTest(unittest.TestCase):
    def test_rejects_variants_of_a_document_across_splits(self):
        plan = {'regression': ['original'], 'holdout': ['photo']}
        manifest = {'documents': [
            {'doc_id': 'original'}, {'doc_id': 'photo', 'base_id': 'original'},
        ]}
        with self.assertRaisesRegex(ValueError, 'family crosses splits'):
            _cases_by_split(plan, manifest)

    def test_scoring_counts_an_invented_invoice_number(self):
        result = score_headers(
            {'invoice_number': None, 'due_date': None, 'scored': ['invoice_number']},
            [{'label': 'document_id', 'value': 'PO-123'}],
            'amount_total_gross',
        )
        self.assertEqual(result, {'expected_absent_headers': 1, 'unexpected_headers': 1})

    def test_dotted_day_first_and_ambiguous_numeric_dates(self):
        self.assertEqual(date('14.08.2023'), date('2023-08-14'))
        self.assertIsNone(date('05/06/2025'))

    def test_candidate_maps_wrapped_cells_and_excludes_footer(self):
        rows = table_records("""
            <table>
              <tr><th>#</th><th>Description</th><th>Qty</th><th>Price</th><th>Total</th></tr>
              <tr><td>123</td><td>Masking<br>tape</td><td>2</td><td>€1,25</td><td>€2,50</td></tr>
              <tr><td></td><td>Grand total</td><td></td><td></td><td>€2,50</td></tr>
            </table>
        """)
        result = score_rows([{
            'reference': '123', 'description': 'Masking tape', 'quantity': 2, 'unit_price': 1.25, 'amount': 2.5,
        }], rows)
        self.assertEqual(result['exact_rows'], 1)
        self.assertEqual(result['correct_cells'], 5)
        self.assertEqual(result['extra_rows'], 0)

    def test_duplicate_rows_match_once_and_accept_documented_alternate(self):
        rows = table_records("""
            <table>
              <tr><th>Description</th><th>Amount</th></tr>
              <tr><td>Handling</td><td>USD 30</td></tr>
              <tr><td>Handling</td><td>USD 20</td></tr>
              <tr><td>Handling</td><td>USD 20</td></tr>
            </table>
        """)
        result = score_rows([
            {'description': 'Handling', 'amount': 550, 'alt_amounts': [30]},
            {'description': 'Handling', 'amount': 20},
        ], rows)
        self.assertEqual(result['exact_rows'], 2)
        self.assertEqual(result['extra_rows'], 1)


def invoice_row(description, amount, page=0):
    return {'fields': [{'label': label, 'value': value, 'source': {'pageIndex': page}}
                       for label, value in ((DESCRIPTION, description), (AMOUNT, amount))]}


class FallbackTest(unittest.TestCase):
    def test_targets_only_pages_with_table_evidence_and_gap_or_balance(self):
        rows = [invoice_row('Filter', '20', page=0), invoice_row('Brought forward', '40', page=1)]
        record = {'lineItems': rows}
        with patch('tools.invoice_benchmark.fallback.visual_rows', side_effect=lambda words: words):
            with patch('tools.invoice_benchmark.fallback.find_table', side_effect=lambda row: object() if row else None):
                ocr = SimpleNamespace(pages=((True,), (True,), (True,), (False,)))
                self.assertEqual(target_pages(record, ocr), {1, 2})
                self.assertEqual(target_pages(record, SimpleNamespace(pages=((True,),))), set())

    def test_extends_only_unique_amount_and_removes_balance_on_occupied_page(self):
        original = [invoice_row('Copy paper', '20'), invoice_row('Tape', '13'),
                    invoice_row('Shop rags', '13'), invoice_row('Brought forward', '40')]
        candidate = [invoice_row('Copy paper A4', '$20'), invoice_row('Tape clear', '13'),
                     invoice_row('Batteries', '5')]
        rows, removed, added, extended = reconcile_page(original, candidate)
        self.assertEqual((removed, added, extended), (1, 0, 1))
        self.assertEqual(rows[0]['fields'][0], {'label': DESCRIPTION, 'value': 'Copy paper A4'})
        self.assertEqual(rows[0]['fields'][1], original[0]['fields'][1])
        self.assertEqual(rows[1:], original[1:3])

    def test_empty_page_skips_ambiguous_repeated_rows(self):
        repeat = invoice_row('Tape', '5')
        distinct = invoice_row('Copy paper', '20')
        second = invoice_row('Batteries', '6')
        summary = invoice_row('Balance carried forward:', '60')
        self.assertEqual(reconcile_page([], [repeat, repeat, distinct, summary]), ([], 0, 0, 0))
        self.assertEqual(reconcile_page([], [repeat, repeat, distinct, second, summary]),
                         ([distinct, second], 0, 2, 0))


class NativePdfRecoveryTest(unittest.TestCase):
    def test_fills_empty_pdf_page_without_replacing_existing_rows(self):
        with pymupdf.open() as doc:
            doc.new_page()
            page = doc.new_page()
            for y, cells in [
                (100, ('Description', 'Qty', 'Price', 'Total')),
                (120, ('Filter cartridge', '2', '10.00', '20.00')),
                (140, ('Masking tape', '3', '5.00', '15.00')),
            ]:
                for x, value in zip((50, 300, 380, 480), cells):
                    page.insert_text((x, y), value)
            content = doc.tobytes()

        previous = invoice_row('Old row', '12.50')
        record = {'pageCount': 2, 'headerFields': [], 'lineItems': [previous]}
        job = SimpleNamespace(media_type='application/pdf', content=content)
        candidate, pages = recover(record, job)
        self.assertEqual(pages, {2: 2})
        self.assertIs(candidate['lineItems'][0], previous)
        self.assertIs(candidate['headerFields'], record['headerFields'])
        self.assertEqual(candidate['lineItems'][1]['fields'][0]['value'], 'Filter cartridge')
        self.assertEqual(candidate['lineItems'][1]['fields'][0]['source']['pageIndex'], 1)

    def test_image_jobs_keep_the_baseline_result(self):
        record = {'pageCount': 2, 'lineItems': []}
        self.assertEqual(recover(record, SimpleNamespace(media_type='image/jpeg')), (record, {}))


if __name__ == '__main__':
    unittest.main()
