import unittest

from research.data.invoice_labels import AMOUNT
from research.data.shared_ocr import SharedOCR, Word
from tools.invoice_benchmark.draft_amount_labels import draft_amount_labels


def invoice():
    def word(text, x, y, width=.04):
        return Word(text, (x, y, x + width, y + .015))

    return SharedOCR(((
        word('Description', .12, .30), word('Qty', .43, .30),
        word('Price', .62, .30), word('Total', .86, .30),
        word('Paper', .12, .35), word('2', .44, .35), word('1269.54', .63, .35),
        word('2', .84, .35, .01), word('539,08', .86, .35),
    ),), 'a' * 64)


class DraftAmountLabelsTests(unittest.TestCase):
    def test_aligns_both_words_of_the_printed_total(self):
        expected = {'document_type': 'invoice', 'lines': [{'description': 'Paper', 'amount': 2539.08}]}
        label, = draft_amount_labels(invoice(), expected)
        self.assertEqual(label['status'], 'draft')
        self.assertEqual(label['annotation']['printed'], '2 539,08')
        self.assertEqual(label['annotation']['word_indices'], [7, 8])
        self.assertEqual(label['annotation']['fieldtype'], AMOUNT)

    def test_keeps_a_separate_currency_symbol_in_the_printed_span(self):
        source = invoice()
        page = (*source.pages[0][:7], Word('£', (.84, .35, .85, .365)),
                Word('539,08', (.86, .35, .90, .365)))
        expected = {'document_type': 'invoice', 'lines': [{'description': 'Paper', 'amount': 539.08}]}
        label, = draft_amount_labels(SharedOCR((page,), source.input_sha256), expected)
        self.assertEqual(label['status'], 'draft')
        self.assertEqual(label['annotation']['printed'], '£ 539,08')
        self.assertEqual(label['annotation']['word_indices'], [7, 8])

    def test_rejects_partial_total_and_price_column_for_training(self):
        expected = {'document_type': 'invoice', 'lines': [
            {'description': 'Paper', 'amount': 539.08},
            {'description': 'Paper', 'amount': 1269.54},
        ]}
        partial, price = draft_amount_labels(invoice(), expected)
        self.assertEqual(partial['status'], 'no_exact_ocr_span')
        self.assertEqual(price['status'], 'needs_review')
        self.assertFalse(price['review_candidates'][0]['amount_column'])

    def test_does_not_reuse_the_same_printed_span_for_multiple_lines(self):
        line = {'description': 'Paper', 'amount': 2539.08}
        first, second = draft_amount_labels(invoice(), {'document_type': 'invoice', 'lines': [line, line]})
        for label in (first, second):
            self.assertEqual(label['status'], 'needs_review')
            self.assertIsNone(label['annotation'])
