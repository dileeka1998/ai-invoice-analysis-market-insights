import unittest

from services.extraction.source_text import hocr_characters, recover_shaded_lines


class ReviewSourceTextTests(unittest.TestCase):
    def test_contrast_adds_shaded_lines_without_replacing_original_text(self):
        original = [{'text': 'A', 'line': 0, 'bbox': [.1, .1, .15, .16]}]
        contrast = [
            {'text': '4', 'line': 0, 'bbox': [.102, .1, .15, .16]},
            {'text': '2', 'line': 0, 'bbox': [.7, .1, .73, .16]},
            {'text': '/', 'line': 0, 'bbox': [.73, .1, .75, .16]},
            {'text': '1', 'line': 0, 'bbox': [.75, .1, .77, .16]},
        ]
        result = recover_shaded_lines(original, contrast)
        self.assertEqual(''.join(character['text'] for character in result), 'A2/1')
        self.assertEqual([character['line'] for character in result], [0, 1, 1, 1])

    def test_preserves_character_geometry_and_lines_inside_an_enlarged_crop(self):
        payload = b"""<html xmlns="http://www.w3.org/1999/xhtml"><body>
        <span class="ocr_line"><span class="ocrx_word">
          <span class="ocrx_cinfo" title="x_bboxes 40 20 80 40; x_conf 98">M</span>
          <span class="ocrx_cinfo" title="x_bboxes 80 20 100 40; x_conf 98">a</span>
        </span><span class="ocrx_word">
          <span class="ocrx_cinfo" title="x_bboxes 120 20 140 40; x_conf 98">Q</span>
        </span></span>
        <span class="ocr_line"><span class="ocrx_word">
          <span class="ocrx_cinfo" title="x_bboxes 0 60 20 80; x_conf 98">P</span>
        </span></span></body></html>"""
        self.assertEqual(hocr_characters(payload, (100, 200, 300, 300), (1000, 500), (400, 200)), [
            {'text': 'M', 'line': 0, 'word': 0, 'bbox': [.12, .42, .14, .44]},
            {'text': 'a', 'line': 0, 'word': 0, 'bbox': [.14, .42, .15, .44]},
            {'text': 'Q', 'line': 0, 'word': 1, 'bbox': [.16, .42, .17, .44]},
            {'text': 'P', 'line': 1, 'word': 0, 'bbox': [.1, .46, .11, .48]},
        ])
