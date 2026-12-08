import unittest

from research.data.shared_ocr import Word
from research.model.layoutlmv3_output import Span, assemble_predictions, decode_page
from research.model.layoutlmv3_targets import BEGIN, FIELD_TYPES, IGNORE, INSIDE, OUTSIDE, token_targets, word_targets


def word(text, x, y):
    return Word(text, (x, y, x + .08, y + .02))


def annotation(kind, box, page=0):
    return {'fieldtype': kind, 'bbox': box, 'page': page}


class LayoutLMv3TargetTests(unittest.TestCase):
    def test_independent_heads_keep_overlapping_fields_and_adjacent_annotations(self):
        words = (word('500.00', .5, .10), word('Paper', .1, .30), word('ream', .19, .30),
                 word('Paper', .1, .42))
        gross, due, description = (
            FIELD_TYPES.index(kind) for kind in ('amount_total_gross', 'amount_due', 'line_item_description')
        )
        targets = word_targets(words, [
            annotation('amount_total_gross', words[0].bbox),
            annotation('amount_due', words[0].bbox),
            annotation('line_item_description', (.1, .30, .27, .32)),
            annotation('line_item_description', words[3].bbox),
            annotation('line_item_description', words[3].bbox, page=1),
        ], page_index=0)
        self.assertEqual(targets.tags[0][gross], BEGIN)
        self.assertEqual(targets.tags[0][due], BEGIN)
        self.assertEqual([row[description] for row in targets.tags], [OUTSIDE, BEGIN, INSIDE, BEGIN])
        self.assertEqual(targets.annotations['line_item_description'], 2)
        self.assertEqual(targets.matched_annotations['line_item_description'], 2)

    def test_special_tokens_and_extra_subwords_are_ignored(self):
        tags = [[BEGIN] * len(FIELD_TYPES), [OUTSIDE] * len(FIELD_TYPES)]
        masked = [IGNORE] * len(FIELD_TYPES)
        self.assertEqual(token_targets(tags, [None, 0, 0, 1, None]), [
            masked, tags[0], masked, tags[1], masked,
        ])
        with self.assertRaisesRegex(ValueError, 'reordered or incomplete'):
            token_targets(tags, [None, 1, 0, None])


class LayoutLMv3OutputTests(unittest.TestCase):
    def test_decode_ignores_extra_subwords_and_preserves_repeated_rows(self):
        words = (word('Paper', .1, .30), word('3', .6, .30), word('Paper', .1, .40), word('3', .6, .40))
        word_ids = [None, 0, 0, 1, 2, 3, None]
        probabilities = [[[1.0, 0.0, 0.0] for _ in FIELD_TYPES] for _ in word_ids]
        description = FIELD_TYPES.index('line_item_description')
        quantity = FIELD_TYPES.index('line_item_quantity')
        for index in (1, 4):
            probabilities[index][description] = [0.1, 0.8, 0.1]
        for index in (3, 5):
            probabilities[index][quantity] = [0.1, 0.8, 0.1]
        probabilities[2][FIELD_TYPES.index('vendor_name')] = [0.0, 1.0, 0.0]
        spans = decode_page(words, word_ids, probabilities, page_index=0)
        spans.append(Span('line_item_quantity', 1, (words[1],), 0.9))
        result = assemble_predictions(spans)
        self.assertEqual(result['header_fields'], [])
        rows = result['line_items']
        self.assertEqual([row['line_item_id'] for row in rows], [0, 1, 2])
        self.assertEqual([[field['text'] for field in row['fields']] for row in rows], [
            ['Paper', '3'], ['Paper', '3'], ['3'],
        ])
        self.assertEqual(rows[0]['fields'][0]['source']['bbox'], list(words[0].bbox))
        self.assertEqual(rows[2]['fields'][0]['source']['page_index'], 1)

    def test_decode_merges_inside_tag_and_keeps_the_source_union(self):
        words = (word('Demo', .10, .10), word('Ltd', .20, .10))
        word_ids = [None, 0, 1, None]
        probabilities = [[[1.0, 0.0, 0.0] for _ in FIELD_TYPES] for _ in word_ids]
        column = FIELD_TYPES.index('vendor_name')
        probabilities[1][column] = [0.0, 0.9, 0.1]
        probabilities[2][column] = [0.0, 0.2, 0.8]
        result = assemble_predictions(decode_page(words, word_ids, probabilities, page_index=0))
        field, = result['header_fields']
        self.assertEqual(field['text'], 'Demo Ltd')
        self.assertEqual(field['source']['bbox'], [words[0].bbox[0], words[0].bbox[1],
                                                 words[1].bbox[2], words[1].bbox[3]])
        self.assertEqual(field['confidence']['value'], 0.8)
