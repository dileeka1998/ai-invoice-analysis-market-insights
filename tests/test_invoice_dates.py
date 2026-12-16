from types import SimpleNamespace
import unittest

from research.data.shared_ocr import SharedOCR, Word
from services.extraction.predictions import extract, initial_record


def dates(*rows):
    words = tuple(
        Word(text, (left, y, right, round(y + .01, 4)), index)
        for index, (y, columns) in enumerate(rows) for text, left, right in columns
    )
    ocr = SharedOCR((words,), 'b' * 64)
    job = SimpleNamespace(id='date-demo', sha256='a' * 64, media_type='application/pdf')
    record = initial_record(extract(job, 0, 'test', ocr=ocr), ocr)
    return {field['label']: field for field in record['headerFields']}


class InvoiceDateTests(unittest.TestCase):
    def test_reads_dates_from_separate_columns_on_the_same_row(self):
        fields = dates(
            (.09, [('Columbus, OH 43215', .05, .30)]),
            (.12, [('billing@example.test', .05, .32), ('Date:', .65, .72), ('03/12/2024', .83, .95)]),
            (.14, [('Due Date:', .05, .18), ('04/30/2024', .30, .42), ('Load Ref:', .65, .77), ('A1234', .82, .96)]),
        )
        self.assertEqual(fields['date_issue']['value'], '03/12/2024')
        self.assertEqual(fields['date_issue']['isoDate'], '2024-03-12')
        self.assertEqual(fields['date_due']['value'], '04/30/2024')
        self.assertEqual(fields['date_due']['isoDate'], '2024-04-30')
        self.assertEqual(fields['date_due']['source']['bbox'], [.30, .14, .42, .15])
        self.assertEqual(fields['date_due']['printedLabel'], 'Due Date:')

    def test_keeps_dates_printed_with_no_evidence_of_numeric_order(self):
        fields = dates(
            (.12, [('Invoice date:', .05, .20), ('04/08/2024', .30, .42)]),
            (.15, [('Due date:', .05, .20), ('05/08/2024', .30, .42)]),
        )
        self.assertEqual(fields['date_issue']['value'], '04/08/2024')
        self.assertNotIn('isoDate', fields['date_issue'])
        self.assertNotIn('isoDate', fields['date_due'])

    def test_recognizes_written_dates_and_leaves_unrelated_dates_unlinked(self):
        fields = dates(
            (.11, [('Shipment date:', .05, .20), ('29 June 2026', .30, .42)]),
            (.15, [('Credit Date:', .05, .20), ('2026/02/28', .30, .42)]),
            (.18, [('Date Due:', .05, .20), ('29 June 2026', .30, .42), ('Hamburg', .68, .78)]),
        )
        self.assertEqual(fields['date_issue']['isoDate'], '2026-02-28')
        self.assertEqual(fields['date_due']['isoDate'], '2026-06-29')

    def test_infers_day_first_from_companion_date(self):
        fields = dates(
            (.12, [('Invoice date:', .05, .20), ('04/08/2024', .30, .42)]),
            (.15, [('Due date:', .05, .20), ('24/08/2024', .30, .42)]),
        )
        self.assertEqual(fields['date_issue']['isoDate'], '2024-08-04')
