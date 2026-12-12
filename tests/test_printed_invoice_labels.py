from types import SimpleNamespace
import unittest

from research.data.shared_ocr import SharedOCR, Word
from services.extraction.predictions import extract, initial_record


def line(index, y, *cells):
    return [Word(text, (left, y, right, y + .016), index) for text, left, right in cells]


class PrintedInvoiceLabelsTests(unittest.TestCase):
    def test_keeps_a_terms_section_with_source_and_stops_before_the_next_field(self):
        page = (line(0, .59, ('TERMS AND CONDITIONS', .10, .31))
                + line(1, .61, ('Please pay', .10, .23))
                + line(5, .61, ('within 30 days.', .25, .38))
                + line(2, .63, ('Late payments incur interest.', .10, .42))
                + line(3, .66, ('Reference:', .10, .18), ('EX-41', .20, .27)))
        ocr = SharedOCR((tuple(page),), 'b' * 64)
        job = SimpleNamespace(id='terms-demo', sha256='a' * 64, media_type='image/jpeg')
        result = initial_record(extract(job, 0, 'test', ocr=ocr), ocr)
        fields = {field['label']: field for field in result['headerFields']}
        self.assertEqual(fields['terms_and_conditions']['value'],
                         'Please pay within 30 days.\nLate payments incur interest.')
        self.assertEqual(fields['terms_and_conditions']['source'], {'pageIndex': 0, 'bbox': [.10, .61, .42, .646]})
        self.assertEqual(fields['printed_reference']['value'], 'EX-41')

    def test_recovers_bilingual_rows_and_separates_header_columns(self):
        page = (
            line(0, .05, ('Example Ltd.', .55, .69), ('Tel. 555 0100', .80, .91))
            + line(1, .30, ('#', .05, .06), ('ITEM', .12, .17), ('DESCRIPTION', .30, .43),
                   ('QTÉ/QTY', .55, .63), ('PRIX/PRICE', .66, .76), ('U/M', .79, .83), ('EXTENSION', .86, .96))
            + line(2, .33, ('10', .05, .07), ('104', .12, .17), ('Example', .20, .27), ('kit', .29, .32),
                   ('6', .58, .59), ('$47.23', .73, .77), ('KT', .80, .82), ('$283.38', .92, .98))
            + line(3, .35, ('6kits/case', .20, .27))
            + line(4, .37, ('Courrier / Carrier:', .03, .14), ('Packing Slip:', .63, .84), ('AB-123', .85, .93))
            + line(5, .52, ('Contact: Example', .03, .22), ('Total:', .84, .88), ('$320.22', .92, .98))
        )
        ocr = SharedOCR((tuple(page),), 'b' * 64)
        job = SimpleNamespace(id='bilingual-demo', sha256='a' * 64, media_type='image/jpeg')
        raw = extract(job, 0, 'test', ocr=ocr)
        self.assertEqual(raw['predictions']['line_items'], [])
        result = initial_record(raw, ocr)
        self.assertEqual(result['pipeline'], 'ocr-rules')
        self.assertEqual(len(result['lineItems']), 1)
        fields = {field['printedLabel']: field.get('printedValue', field['value']) for field in result['lineItems'][0]['fields']}
        self.assertEqual(fields, {'DESCRIPTION': 'Example kit 6kits/case', 'QTÉ/QTY': '6',
                                  'PRIX/PRICE': '$47.23', 'EXTENSION': '$283.38'})
        headers = {field['label']: field for field in result['headerFields']}
        self.assertEqual(headers['vendor_name']['value'], 'Example Ltd.')
        self.assertEqual(headers['amount_total_gross']['printedValue'], '$320.22')
        self.assertEqual(headers['printed_packing_slip']['value'], 'AB-123')
        self.assertNotIn('printed_courrier_carrier', headers)

    def test_keeps_ocr_labels_without_changing_prediction_ids_values_or_coordinates(self):
        page = (
            line(0, .05, ('Paper Ltd', .1, .2))
            + line(1, .12, ('INVOICE #:', .1, .23), ('TEST-45', .27, .35))
            + line(2, .18, ('Issued By:', .1, .22))
            + line(3, .18, ('Paper Ltd', .28, .4))
            + line(4, .30, ('Description', .10, .23), ('Qty.', .45, .48),
                   ('Unit Price', .61, .69), ('Net Amount', .73, .81), ('Gross Amount', .86, .96))
            + line(5, .34, ('Paper', .10, .19), ('2', .45, .48), ('10.00', .63, .68),
                   ('15.00', .75, .8), ('20.00', .9, .95))
            + line(6, .60, ('Balance Due:', .10, .25), ('USD', .30, .34), ('20.00', .36, .44))
        )
        ocr = SharedOCR((tuple(page),), 'b' * 64)
        job = SimpleNamespace(id='label-demo', sha256='a' * 64, media_type='application/pdf')
        raw = extract(job, 0, 'test', ocr=ocr)
        record = initial_record(raw, ocr)
        headers = {field['label']: field for field in record['headerFields']}
        self.assertEqual(headers['document_id']['printedLabel'], 'INVOICE #:')
        self.assertEqual(headers['vendor_name']['printedLabel'], 'Issued By:')
        self.assertEqual(headers['amount_due']['printedLabel'], 'Balance Due:')
        self.assertNotIn('printedLabel', headers['currency_code_amount_due'])
        self.assertEqual({field['printedLabel']: field['value'] for field in record['lineItems'][0]['fields']},
                         {'Description': 'Paper', 'Qty.': '2', 'Unit Price': '10.00', 'Gross Amount': '20.00'})
        self.assertEqual(record['headerFields'][0]['value'], 'TEST-45')
        self.assertEqual(record['headerFields'][0]['source']['bbox'], [.27, .12, .35, .136])
        self.assertNotIn('printedLabel', raw['predictions']['header_fields'][0])
        self.assertNotIn('printedLabel', initial_record(raw)['headerFields'][0])

    def test_discovers_client_due_date_and_unfamiliar_labels_without_duplicate_fields(self):
        page = (
            line(0, .05, ('company@example.test', .10, .20))
            + line(1, .11, ('CLIENT', .1, .2), (':Jane', .21, .27), ('Example', .28, .34))
            + line(2, .14, ('Work Order:', .1, .20), ('WO-45', .23, .29))
            + line(3, .17, ('DATE:', .1, .20), ('2026-12-12', .23, .35))
            + line(4, .20, ('DUE DATE:', .1, .20), ('2027-01-12', .23, .35))
            + line(5, .23, ('https://example.test', .10, .26))
            + line(6, .37, ('Description', .1, .24), ('Qty', .45, .48), ('Total', .86, .96))
            + line(7, .42, ('Color: Blue', .1, .24), ('2', .45, .48), ('20.00', .86, .96))
        )
        ocr = SharedOCR((tuple(page),), 'b' * 64)
        job = SimpleNamespace(id='explicit-label-demo', sha256='a' * 64, media_type='image/jpeg')
        raw = extract(job, 0, 'test', ocr=ocr)
        self.assertIn('vendor_name', [field['fieldtype'] for field in raw['predictions']['header_fields']])

        record = initial_record(raw, ocr)
        fields = {field['label']: (field['printedLabel'], field['value']) for field in record['headerFields']}
        self.assertEqual(fields, {
            'date_issue': ('DATE:', '2026-12-12'),
            'customer_name': ('CLIENT :', 'Jane Example'),
            'printed_work_order': ('Work Order:', 'WO-45'),
            'date_due': ('DUE DATE:', '2027-01-12'),
        })
        customer = next(field for field in record['headerFields'] if field['label'] == 'customer_name')
        self.assertEqual(customer['source'], {'pageIndex': 0, 'bbox': [.21, .11, .34, .126]})
        self.assertEqual(len(record['lineItems']), 1)

    def test_retains_aligned_address_lines_and_stops_before_other_fields(self):
        page = (
            line(0, .15, ('ADDRESS:', .10, .20), ('1410 Saint-Amour', .22, .36))
            + line(1, .176, ('Unrelated text', .68, .82))
            + line(2, .18, ('St-Laurent', .10, .20))
            + line(3, .21, ('H4S 1J2', .10, .19))
            + line(4, .24, ('EMAIL:', .10, .16), ('buyer@example.test', .18, .40))
            + line(5, .27, ('Office hours', .10, .21))
            + line(6, .40, ('Shipping address:', .10, .23), ('9 Market Road', .24, .36))
            + line(7, .53, ('Separate block', .10, .22))
        )
        ocr = SharedOCR((tuple(page),), 'b' * 64)
        job = SimpleNamespace(id='address-demo', sha256='a' * 64, media_type='image/jpeg')
        record = initial_record(extract(job, 0, 'test', ocr=ocr), ocr)
        fields = {field['label']: field for field in record['headerFields']}
        address = fields['printed_address']
        self.assertEqual(address['value'], '1410 Saint-Amour\nSt-Laurent\nH4S 1J2')
        self.assertEqual(address['source'], {'pageIndex': 0, 'bbox': [.10, .15, .36, .21 + .016]})
        self.assertEqual(fields['printed_email']['value'], 'buyer@example.test')
        self.assertEqual(fields['printed_shipping_address']['value'], '9 Market Road')

    def test_preserves_line_item_currency_marks_without_assigning_an_invoice_currency(self):
        page = (
            line(0, .20, ('Description', .10, .23), ('Qty', .45, .48),
                   ('Price', .58, .65), ('Total', .86, .96))
            + line(1, .24, ('Paper', .10, .19), ('4', .45, .48), ('$22', .58, .65), ('$88', .88, .95))
            + line(2, .28, ('Box', .10, .19), ('2', .45, .48), ('€', .58, .592),
                   ('12.00', .597, .65), ('24.00', .88, .93), ('EUR', .935, .98))
        )
        ocr = SharedOCR((tuple(page),), 'b' * 64)
        job = SimpleNamespace(id='currency-demo', sha256='a' * 64, media_type='image/jpeg')
        raw = extract(job, 0, 'test', ocr=ocr)
        record = initial_record(raw, ocr)
        self.assertEqual(record['headerFields'], [])
        amounts = [{field['label']: (field['value'], field.get('printedValue')) for field in row['fields']}
                   for row in record['lineItems']]
        self.assertEqual(amounts[0]['line_item_unit_price_gross'], ('22', '$22'))
        self.assertEqual(amounts[0]['line_item_amount_gross'], ('88', '$88'))
        self.assertEqual(amounts[1]['line_item_unit_price_gross'], ('12.00', '€ 12.00'))
        self.assertEqual(amounts[1]['line_item_amount_gross'], ('24.00', '24.00 EUR'))
        self.assertNotIn('printedValue', raw['predictions']['line_items'][0]['fields'][-1])

    def test_inferred_vendor_has_no_label_and_each_table_uses_its_own_heading(self):
        page = (
            line(0, .05, ('Paper Ltd', .1, .2))
            + line(1, .30, ('Description', .10, .23), ('Qty', .45, .48), ('Amount', .86, .96))
            + line(2, .34, ('Paper', .10, .19), ('1', .45, .48), ('20.00', .9, .95))
            + line(3, .44, ('Grand Total', .10, .23), ('20.00', .9, .95))
            + line(4, .60, ('Details', .10, .23), ('Quantity', .45, .52), ('Gross Amount', .86, .96))
            + line(5, .64, ('Folder', .10, .19), ('3', .45, .48), ('30.00', .9, .95))
        )
        ocr = SharedOCR((tuple(page),), 'b' * 64)
        job = SimpleNamespace(id='table-demo', sha256='a' * 64, media_type='image/png')
        record = initial_record(extract(job, 0, 'test', ocr=ocr), ocr)
        vendor = next(field for field in record['headerFields'] if field['label'] == 'vendor_name')
        self.assertEqual(vendor['value'], 'Paper Ltd')
        self.assertNotIn('printedLabel', vendor)
        self.assertEqual([[field['printedLabel'] for field in row['fields']] for row in record['lineItems']],
                         [['Description', 'Qty', 'Amount'], ['Details', 'Quantity', 'Gross Amount']])
