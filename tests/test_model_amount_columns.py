import unittest

from research.data.invoice_labels import AMOUNT, DESCRIPTION
from research.data.shared_ocr import SharedOCR, Word
from tools.invoice_benchmark.model_amount_columns import resolve_model_amount_columns


def make_record(model_fields):
    return {'lineItems': [{'id': 0, 'fields': model_fields}]}


def field(id, label, value, x, y=.35):
    return {'id': id, 'label': label, 'value': value,
            'source': {'pageIndex': 0, 'bbox': [x, y, x + .06, y + .01]}}


def fixture(heading='Total'):
    def word(text, x, y):
        return Word(text, (x, y, x + .05, y + .015))

    return SharedOCR(((
        word('Description', .12, .30), word('Qty', .43, .30), word('Price', .62, .30), word(heading, .86, .30),
        word('Paper', .12, .35), word('2', .44, .35), word('10.00', .63, .35), word('20.00', .87, .35),
        word('Total', .60, .42), word('20.00', .87, .42),
    ),), 'a' * 64)


class ModelAmountColumnsTests(unittest.TestCase):
    def test_keeps_the_model_span_in_the_printed_total_column(self):
        description = field('description', DESCRIPTION, 'Paper', .12)
        price = field('price', AMOUNT, '10.00', .63)
        total = field('total', AMOUNT, '20.00', .87)
        record = make_record([description, price, total])
        updated, resolved = resolve_model_amount_columns(record, fixture())
        self.assertEqual(updated['lineItems'][0]['fields'], [description, total])
        self.assertEqual(resolved, 1)
        self.assertEqual(record['lineItems'][0]['fields'], [description, price, total])

    def test_leaves_conflicting_formats_and_footer_rows_alone(self):
        examples = [
            (fixture('Total USD'), make_record([
                field('price', AMOUNT, '10.00', .63), field('total', AMOUNT, '20.00', .87),
            ])),
            (fixture(), make_record([
                field('price', AMOUNT, '10.00', .63, y=.42), field('total', AMOUNT, '20.00', .87, y=.42),
            ])),
            (fixture(), make_record([
                field('first', AMOUNT, '10.00', .84), field('second', AMOUNT, '20.00', .87),
            ])),
        ]
        for ocr, record in examples:
            self.assertEqual(resolve_model_amount_columns(record, ocr), (record, 0))
