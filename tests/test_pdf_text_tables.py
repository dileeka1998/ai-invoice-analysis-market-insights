from hashlib import sha256
from time import monotonic
from types import SimpleNamespace
import unittest

import pymupdf

from services.extraction.pdf_text_tables import recover_pdf_text_rows


class PdfTextTableTests(unittest.TestCase):
    def test_recovers_only_missing_pages_and_preserves_printed_evidence(self):
        with pymupdf.open() as document:
            document.new_page()
            page = document.new_page()
            for y, cells in [
                (100, ('Description', 'Qty', 'Price', 'Total')),
                (120, ('Brought forward', '', '', '$40.00')),
                (140, ('Filter cartridge', '2', '$10.00', '$20.00')),
                (160, ('Masking tape', '3', '$5.00', '$15.00')),
            ]:
                for x, value in zip((50, 300, 380, 480), cells):
                    page.insert_text((x, y), value)
            content = document.tobytes()
        job = SimpleNamespace(media_type='application/pdf', content=content, sha256=sha256(content).hexdigest())
        existing = {'id': 4, 'fields': [{'source': {'pageIndex': 0}}]}
        record = {'pageCount': 2, 'lineItems': [existing]}
        rows = recover_pdf_text_rows(job, record, monotonic() + 20)
        self.assertIs(rows[0], existing)
        self.assertEqual([row['id'] for row in rows], [4, 5, 6])
        self.assertEqual(rows[1]['provenance'], 'pdf_text')
        fields = {field['label']: field for field in rows[1]['fields']}
        description = fields['line_item_description']
        self.assertEqual(description['printedLabel'], 'Description')
        self.assertEqual(description['value'], 'Filter cartridge')
        self.assertEqual(description['source']['pageIndex'], 1)
        self.assertTrue(all(0 <= edge <= 1 for edge in description['source']['bbox']))
        self.assertEqual(fields['line_item_amount_gross']['printedValue'], '$20.00')
        already_recovered = {**record, 'lineItems': rows}
        self.assertIs(recover_pdf_text_rows(job, already_recovered, monotonic() + 20), rows)

    def test_does_not_retry_image_or_expired_jobs(self):
        record = {'pageCount': 2, 'lineItems': []}
        for media, deadline in (('image/png', monotonic() + 20), ('application/pdf', monotonic() - 1)):
            self.assertIs(recover_pdf_text_rows(SimpleNamespace(media_type=media), record, deadline), record['lineItems'])
