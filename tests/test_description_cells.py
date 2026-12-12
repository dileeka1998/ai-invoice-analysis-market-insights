import unittest

from research.data.invoice_labels import AMOUNT, DESCRIPTION
from research.data.shared_ocr import SharedOCR, Word
from research.model.description_cells import join_description_cells


def field(field_id, word, label=DESCRIPTION, page=0, confidence=0.9):
    return {
        'field_id': field_id, 'fieldtype': label, 'text': word.text,
        'source': {'bbox': list(word.bbox), 'page_index': page},
        'confidence': {'value': confidence, 'score_type': 'probability'},
        'chunk_ids': [f'chunk-{field_id}'],
    }


def row(row_id, *fields):
    return {'line_item_id': row_id, 'fields': list(fields)}


class DescriptionCellTests(unittest.TestCase):
    def setUp(self):
        self.first = Word('Steel', (0.10, 0.20, 0.15, 0.22))
        self.second = Word('bracket', (0.16, 0.20, 0.25, 0.22), line_index=9)
        self.amount = Word('10.00', (0.80, 0.20, 0.86, 0.22))
        self.anchor_row = row(7, field('anchor', self.first), field('amount', self.amount, AMOUNT))

    def join(self, rows, words, other_pages=()):
        predictions = {'line_items': rows, 'header_fields': []}
        result, joins = join_description_cells(predictions, SharedOCR((words, *other_pages), 'test'))
        return result['line_items'], joins

    def test_joins_a_visual_line_across_ocr_segments(self):
        donor = row(9, field('donor', self.second, confidence=0.7))
        rows, joins = self.join([self.anchor_row, donor], (self.second, self.amount, self.first))
        self.assertEqual(joins, [('anchor', 'donor')])
        self.assertEqual([item['line_item_id'] for item in rows], [7])
        joined, amount = rows[0]['fields']
        self.assertEqual(joined['text'], 'Steel bracket')
        self.assertEqual(joined['source']['bbox'], [0.10, 0.20, 0.25, 0.22])
        self.assertEqual(joined['confidence']['value'], 0.7)
        self.assertEqual(joined['chunk_ids'], ['chunk-anchor', 'chunk-donor'])
        self.assertEqual(amount, self.anchor_row['fields'][1])
        self.assertEqual(self.anchor_row['fields'][0]['text'], 'Steel')

    def test_joins_fragments_in_one_anchored_row(self):
        original = row(7, *self.anchor_row['fields'], field('donor', self.second))
        rows, joins = self.join([original], (self.first, self.amount, self.second))
        self.assertEqual(joins, [('anchor', 'donor')])
        self.assertEqual([item['text'] for item in rows[0]['fields']], ['Steel bracket', '10.00'])

    def test_joins_an_aligned_wrapped_line_in_reading_order(self):
        above = Word('Stainless', (0.10, 0.172, 0.22, 0.192))
        donor = row(2, field('donor', above))
        rows, joins = self.join([donor, self.anchor_row], (self.first, self.amount, above))
        self.assertEqual(joins, [('anchor', 'donor')])
        self.assertEqual(rows[0]['fields'][0]['text'], 'Stainless Steel')

    def test_keeps_other_anchored_rows_and_unanchored_repeats(self):
        duplicate = Word('STEEL', (0.10, 0.227, 0.15, 0.247))
        distinct = Word('Copper', (0.10, 0.227, 0.15, 0.247))
        other_amount = Word('12.00', (0.80, 0.227, 0.86, 0.247))
        for word, alternatives in (
            (duplicate, []),
            (distinct, [field('other-amount', other_amount, AMOUNT)]),
        ):
            with self.subTest(word=word.text):
                rows = [self.anchor_row, row(9, field('donor', word), *alternatives)]
                self.assertEqual(self.join(rows, (self.first, self.amount, word, other_amount)), (rows, []))

    def test_keeps_other_pages_and_words_between_fragments(self):
        distant = Word('bracket', (0.18, 0.20, 0.25, 0.22))
        intervening = Word('X', (0.155, 0.20, 0.17, 0.22))
        rows = [self.anchor_row, row(9, field('donor', distant))]
        self.assertEqual(self.join(rows, (self.first, intervening, distant, self.amount)), (rows, []))
        rows = [self.anchor_row, row(9, field('donor', distant, page=1))]
        self.assertEqual(self.join(rows, (self.first, self.amount), ((distant,),)), (rows, []))

    def test_keeps_ambiguous_wrap_between_two_anchored_rows(self):
        middle = Word('bracket', (0.10, 0.226, 0.18, 0.246))
        last = Word('Copper', (0.10, 0.252, 0.15, 0.272))
        last_amount = Word('14.00', (0.80, 0.252, 0.86, 0.272))
        rows = [
            self.anchor_row, row(8, field('donor', middle)),
            row(9, field('last', last), field('last-amount', last_amount, AMOUNT)),
        ]
        self.assertEqual(self.join(rows, (self.first, self.amount, middle, last, last_amount)), (rows, []))


if __name__ == '__main__':
    unittest.main()
