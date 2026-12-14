import unittest

from research.data.invoice_labels import AMOUNT, DESCRIPTION, PRICE
from research.data.shared_ocr import SharedOCR, Word
from tools.docile_amount_recovery import recover_docile_amounts


def word(text, x, y=.35, width=.03):
    return Word(text, (x, y, x + width, y + .015))


def field(word, fieldtype=AMOUNT, row=9):
    return {'fieldtype': fieldtype, 'page': 0, 'bbox': list(word.bbox), 'text': word.text,
            'score': .8, 'use_only_for_ap': False, 'line_item_id': row}


class DocileAmountRecoveryTests(unittest.TestCase):
    def test_recovers_total_in_place_and_keeps_other_field_types(self):
        headers = (word('Description', .10, .30), word('Qty', .42, .30),
                   word('Price', .61, .30), word('Amount', .85, .30))
        description, quantity, price = word('Paper', .10), word('2', .42), word('1269,54', .62)
        prefix, suffix = word('2', .85, width=.01), word('539,08', .865, width=.05)
        ocr = SharedOCR((headers + (description, quantity, price, prefix, suffix),), 'fixture')
        fields = [field(description, DESCRIPTION), field(quantity), field(price),
                  field(price, PRICE), field(suffix)]
        recovered, stats = recover_docile_amounts(fields, ocr)
        self.assertEqual(stats, {'split_amount_rows': 1, 'resolved_amount_rows': 1})
        self.assertEqual(recovered[:2], [fields[0], fields[3]])
        self.assertEqual(recovered[2], {**fields[4], 'text': '2 539,08',
                                       'bbox': [.85, .35, suffix.bbox[2], suffix.bbox[3]]})
        self.assertEqual(fields[4]['text'], '539,08')

    def test_does_not_use_an_ap_only_amount_as_an_anchor(self):
        original = {**field(word('539,08', .865)), 'use_only_for_ap': True}
        recovered, stats = recover_docile_amounts([original], SharedOCR(((),), 'fixture'))
        self.assertEqual(recovered, [original])
        self.assertEqual(stats, {'split_amount_rows': 0, 'resolved_amount_rows': 0})
