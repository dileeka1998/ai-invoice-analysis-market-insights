import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.baseline.run_header_baseline import extract_pdf


def ocr_payload(pages):
    return json.dumps({'pages': [
        {'page_idx': page, 'blocks': [{'lines': [
            {'words': [
                {'value': text, 'geometry': [[left, top], [right, bottom]]}
                for text, (left, top, right, bottom) in line
            ]}
            for line in lines
        ]}]}
        for page, lines in enumerate(pages)
    ]}).encode()


class HeaderBaselineTests(unittest.TestCase):
    def extract(self, pages):
        payload = ocr_payload(pages)
        pdf = b'%PDF-1.4\nfixture input for source fingerprint'
        with TemporaryDirectory() as temporary:
            folder = Path(temporary)
            pdf_path, ocr_path = folder / 'invoice.pdf', folder / 'ocr.json'
            pdf_path.write_bytes(pdf)
            ocr_path.write_bytes(payload)
            record = extract_pdf('fictional-invoice', pdf_path, ocr_path, 'fictional-base01')
        self.assertEqual(record['document']['source_sha256'], hashlib.sha256(pdf).hexdigest())
        self.assertEqual(record['method']['ocr']['input_sha256'], hashlib.sha256(payload).hexdigest())
        self.assertEqual(record['predictions']['line_items'], [])
        return record

    def test_detects_six_headers_and_preserves_value_coordinates(self):
        record = self.extract([[
            [('Demo', (.10, .05, .17, .07)), ('Paper', (.18, .05, .26, .07)), ('Ltd', (.27, .05, .32, .07))],
            [('Invoice', (.10, .12, .18, .14)), ('No:', (.19, .12, .22, .14)), ('INV-010', (.24, .12, .31, .14))],
            [('Invoice Date', (.10, .18, .22, .20))],
            [('2026-12-08', (.30, .18, .42, .20))],
            [('Due Date', (.10, .25, .20, .27)), ('2027-01-08', (.24, .25, .36, .27))],
        ], [
            [('Subtotal', (.10, .67, .19, .69)), ('95.00', (.26, .67, .32, .69))],
            [('Grand Total', (.10, .72, .23, .74)), ('100.00', (.26, .72, .32, .74))],
            [('Balance Due', (.10, .80, .23, .82)), ('USD', (.26, .80, .30, .82)), ('40.00', (.31, .80, .38, .82))],
        ]])
        fields = {field['fieldtype']: field for field in record['predictions']['header_fields']}
        self.assertEqual({kind: field['text'] for kind, field in fields.items()}, {
            'vendor_name': 'Demo Paper Ltd', 'document_id': 'INV-010', 'date_issue': '2026-12-08',
            'amount_total_gross': '100.00', 'amount_due': '40.00', 'currency_code_amount_due': 'USD',
        })
        self.assertEqual(fields['date_issue']['source'], {'page_index': 0, 'bbox': [.30, .18, .42, .20]})
        self.assertEqual(fields['amount_due']['source'], {'page_index': 1, 'bbox': [.31, .80, .38, .82]})
        self.assertEqual(fields['currency_code_amount_due']['source']['bbox'], [.26, .80, .30, .82])
        self.assertEqual(fields['amount_due']['confidence']['score_type'], 'heuristic')
        self.assertEqual(record['document']['page_count'], 2)

    def test_absent_headers_stay_absent_and_currency_is_preserved_as_printed(self):
        record = self.extract([[
            [('Due Date 2027-01-08', (.10, .15, .42, .17))],
            [('Subtotal 95.00', (.10, .55, .34, .57))],
            [('Tax Total 5.00', (.10, .60, .34, .62))],
            [('Total Amount Due', (.10, .85, .30, .88)), ('$', (.32, .85, .33, .88)),
             ('50.00', (.34, .85, .44, .88))],
        ]])
        self.assertEqual(
            [(field['fieldtype'], field['text']) for field in record['predictions']['header_fields']],
            [('amount_due', '50.00'), ('currency_code_amount_due', '$')],
        )
        self.assertEqual(record['predictions']['header_fields'][1]['source']['bbox'], [.32, .85, .33, .88])

    def test_empty_ocr_page_returns_valid_record_with_warning(self):
        record = self.extract([[]])
        self.assertEqual(record['predictions']['header_fields'], [])
        self.assertEqual(record['processing']['status'], 'completed')
        self.assertEqual(record['processing']['warnings'][0]['code'], 'NO_FIELDS_FOUND')
