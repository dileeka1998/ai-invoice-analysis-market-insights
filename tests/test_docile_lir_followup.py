import unittest

from docile.dataset import Field

from research.data.invoice_labels import AMOUNT, DESCRIPTION
from tools.docile_lir_compare import apply_policy


def field(label, value, confidence, *, row=0, page=0):
    return Field.from_dict({
        'bbox': [0.1, 0.2, 0.3, 0.4], 'page': page, 'score': confidence,
        'text': value, 'fieldtype': label, 'line_item_id': row,
    })


class DocileLirFollowupTest(unittest.TestCase):
    def test_filters_implausible_predictions_before_selecting_highest_confidence(self):
        description = field(DESCRIPTION, 'Filter cartridge', 0.6)
        valid = field(AMOUNT, '12.50', 0.6)
        predictions = [field(DESCRIPTION, 'Grand total', 0.95), description,
                       field(AMOUNT, 'Invoice page two', 0.99), valid,
                       field(AMOUNT, '50.00', 0.5)]
        self.assertEqual(apply_policy('plausible-single-values', predictions, []), [description, valid])

    def test_preserves_independent_values_across_rows_and_pages(self):
        predictions = [field(AMOUNT, '12.50', 0.7), field(AMOUNT, '12.50', 0.7, row=1),
                       field(AMOUNT, '12.50', 0.7, page=1)]
        self.assertCountEqual(apply_policy('plausible-single-values', predictions, []), predictions)


if __name__ == '__main__':
    unittest.main()
