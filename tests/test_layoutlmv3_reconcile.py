import unittest

from research.data.shared_ocr import Word
from research.model.layoutlmv3_output import Span, assemble_predictions, decode_words
from research.model.layoutlmv3_reconcile import deduplicate_spans, reconcile_rows, recover_boundary_words, same_ocr_line
from research.model.layoutlmv3_targets import FIELD_TYPES

DESCRIPTION = 'line_item_description'
QUANTITY = 'line_item_quantity'


def scores(kind, values):
    row = [[1.0, 0.0, 0.0] for _ in FIELD_TYPES]
    row[FIELD_TYPES.index(kind)] = values
    return row


class ReconciliationTests(unittest.TestCase):
    def test_boundary_recovery_preserves_original_box_and_alternate_chunk(self):
        words = [Word('recycled', (.1, .2, .2, .22), 4), Word('stock', (.21, .2, .3, .22), 4)]
        self.assertTrue(same_ocr_line(*words))
        self.assertFalse(same_ocr_line(words[0], Word('paper', (.21, .23, .3, .25), 5)))
        probabilities = [scores(DESCRIPTION, [.1, .8, .1]), scores(DESCRIPTION, [.60, .2, .2])]
        previous = probabilities[0]
        alternate = scores(DESCRIPTION, [.15, .05, .80])
        repairs = recover_boundary_words(probabilities, {1: ('page-0-chunk-0', previous, alternate)})
        self.assertEqual(len(repairs), 1)
        spans = decode_words(words, probabilities, 0, ['page-0-chunk-0', 'page-0-chunk-1'],
                             {(1, DESCRIPTION): repairs[0]['chunk_id']})
        field, = assemble_predictions(spans)['line_items'][0]['fields']
        self.assertEqual(field['text'], 'recycled stock')
        self.assertEqual(field['source']['bbox'], [.1, .2, .3, .22])
        self.assertEqual(field['chunk_ids'], ['page-0-chunk-0'])
        probabilities[1] = scores(DESCRIPTION, [.1, .8, .1])
        self.assertEqual(recover_boundary_words(probabilities, {1: ('alternate', previous, alternate)}), [])

    def test_duplicates_use_source_identity_while_repeated_purchases_survive(self):
        first = Span(DESCRIPTION, 0, (Word('Paper', (.1, .2, .2, .22)),), .6, ('page-0-chunk-0',))
        duplicate = Span(DESCRIPTION, 0, first.words, .9, ('page-0-chunk-1',))
        repeated = Span(DESCRIPTION, 0, (Word('Paper', (.1, .3, .2, .32)),), .9)
        result = deduplicate_spans([first, duplicate, repeated])
        self.assertEqual(len(assemble_predictions(result)['line_items']), 2)
        self.assertEqual(result[0].confidence, .9)
        self.assertEqual(result[0].chunk_ids, ('page-0-chunk-0', 'page-0-chunk-1'))

    def test_continuation_keeps_source_pages_and_rejects_competing_quantities(self):
        earlier = Span(DESCRIPTION, 0, (Word('recycled-', (.1, .93, .2, .95)),), .8)
        later = Span(DESCRIPTION, 1, (Word('stock', (.1, .03, .2, .05)),), .8)
        quantity = Span(QUANTITY, 1, (Word('2', (.5, .03, .55, .05)),), .8)
        rows = assemble_predictions([earlier, later, quantity])['line_items']
        result = reconcile_rows(rows)
        self.assertEqual(len(result), 1)
        self.assertEqual([field['source']['page_index'] for field in result[0]['fields']], [0, 1, 1])
        self.assertEqual(len(rows), 2)

        competing = Span(QUANTITY, 0, (Word('2', (.5, .93, .55, .95)),), .8)
        self.assertEqual(len(reconcile_rows(assemble_predictions([earlier, competing, later, quantity])['line_items'])), 2)
        repeated = Span(DESCRIPTION, 1, (Word('recycled-', (.1, .03, .2, .05)),), .8)
        self.assertEqual(len(reconcile_rows(assemble_predictions([earlier, repeated, quantity])['line_items'])), 2)
