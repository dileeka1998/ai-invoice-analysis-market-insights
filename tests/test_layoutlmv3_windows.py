import unittest

from research.data.shared_ocr import Word
from research.model.layoutlmv3_output import assemble_predictions, decode_words
from research.model.layoutlmv3_targets import FIELD_TYPES
from research.model.layoutlmv3_windows import TokenWindow, plan_windows, word_owners


class TokenWindowTests(unittest.TestCase):
    def test_limit_overlap_and_tail_coverage(self):
        self.assertEqual(plan_windows(0), [])
        self.assertEqual(plan_windows(510), [TokenWindow(0, 510)])
        self.assertEqual(plan_windows(511), [TokenWindow(0, 510), TokenWindow(446, 511)])
        windows = plan_windows(1300)
        self.assertLessEqual(max(window.model_tokens for window in windows), 512)
        self.assertEqual({token for window in windows for token in range(window.start, window.stop)}, set(range(1300)))
        self.assertTrue(all(left.stop - right.start == 64 for left, right in zip(windows, windows[1:])))
        with self.assertRaises(ValueError):
            plan_windows(600, overlap=510)

    def test_overlap_ownership_prefers_context_then_earlier_window(self):
        windows = plan_windows(9, overlap=3, max_tokens=8)
        self.assertEqual(word_owners(list(range(9)), windows), [0] * 5 + [1] * 4)
        self.assertEqual(word_owners([0, 529], plan_windows(530)), [0, 1])
        with self.assertRaisesRegex(ValueError, 'uncovered'):
            word_owners([4], [TokenWindow(0, 4)])

    def test_span_crossing_windows_retains_original_box_and_both_chunk_ids(self):
        words = [
            Word('North', (.1, .2, .2, .3)),
            Word('Supply', (.2, .2, .3, .3)),
            Word('Ltd', (.3, .2, .4, .3)),
        ]
        column = FIELD_TYPES.index('vendor_name')
        probabilities = [[[1.0, 0.0, 0.0] for _ in FIELD_TYPES] for _ in words]
        probabilities[0][column] = [0.0, 0.9, 0.1]
        probabilities[1][column] = [0.0, 0.2, 0.8]
        probabilities[2][column] = [0.0, 0.3, 0.7]
        spans = decode_words(
            words, probabilities, 2, ['page-2-chunk-0', 'page-2-chunk-1', 'page-2-chunk-1'],
        )
        field, = assemble_predictions(spans)['header_fields']
        self.assertEqual(field['text'], 'North Supply Ltd')
        self.assertEqual(field['source'], {'page_index': 2, 'bbox': [.1, .2, .4, .3]})
        self.assertEqual(field['chunk_ids'], ['page-2-chunk-0', 'page-2-chunk-1'])
