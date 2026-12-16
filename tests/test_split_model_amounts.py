import unittest

from research.data.invoice_labels import AMOUNT
from research.data.shared_ocr import SharedOCR, Word
from tools.invoice_benchmark.export_ipp import export_record
from tools.invoice_benchmark.split_model_amounts import recover_split_model_amounts


def word(text, x, y=.35, width=.025):
    return Word(text, (x, y, x + width, y + .015))


def field(id, source):
    return {'id': id, 'label': AMOUNT, 'value': source.text,
            'source': {'pageIndex': 0, 'bbox': list(source.bbox)}}


def fixture(prefix, suffix, heading='Amount'):
    page = (word('Description', .1, .30), word('Price', .6, .30), word(heading, .85, .30),
            word('Paper', .1), word('1269,54', .6), prefix, suffix)
    return SharedOCR((page,), 'test')


class SplitModelAmountsTests(unittest.TestCase):
    def test_recovers_omitted_prefix_or_merges_two_modeled_fragments(self):
        prefix, suffix = word('2', .85, width=.01), word('539,08', .865, width=.05)
        ocr = fixture(prefix, suffix)
        for fields in ([field('suffix', suffix)], [field('prefix', prefix), field('suffix', suffix)]):
            record = {'headerFields': [], 'lineItems': [{'id': 0, 'fields': fields}]}
            updated, count = recover_split_model_amounts(record, ocr)
            self.assertEqual(count, 1)
            merged, = updated['lineItems'][0]['fields']
            self.assertEqual(merged['printedValue'], '2 539,08')
            self.assertEqual(merged['source']['bbox'], [.85, .35, suffix.bbox[2], suffix.bbox[3]])
            self.assertEqual(export_record(updated)['line_items'][0]['amount'], 2539.08)
            self.assertEqual(record['lineItems'][0]['fields'], fields)

    def test_leaves_unanchored_or_ambiguous_amounts_alone(self):
        prefix, suffix = word('2', .85, width=.01), word('539,08', .865, width=.05)
        record = {'lineItems': [{'id': 0, 'fields': [field('suffix', suffix)]}]}
        split_rows = {'lineItems': [{'id': 0, 'fields': [field('prefix', prefix)]}, *record['lineItems']]}
        no_suffix = {'lineItems': [{'id': 0, 'fields': [field('prefix', prefix)]}]}
        cases = (
            (record, fixture(word('2', .80, width=.01), suffix)),
            (record, fixture(prefix, suffix, heading='Amount USD')),
            (split_rows, fixture(prefix, suffix)),
            (no_suffix, fixture(prefix, suffix)),
        )
        for original, ocr in cases:
            self.assertEqual(recover_split_model_amounts(original, ocr), (original, 0))
