import unittest

from services.extraction.source_text import hocr_characters


class ReviewSourceTextTests(unittest.TestCase):
    def test_preserves_character_geometry_and_lines_inside_an_enlarged_crop(self):
        payload = b"""<html xmlns="http://www.w3.org/1999/xhtml"><body>
        <span class="ocr_line"><span class="ocrx_word">
          <span class="ocrx_cinfo" title="x_bboxes 40 20 80 40; x_conf 98">M</span>
          <span class="ocrx_cinfo" title="x_bboxes 80 20 100 40; x_conf 98">a</span>
        </span></span>
        <span class="ocr_line"><span class="ocrx_word">
          <span class="ocrx_cinfo" title="x_bboxes 0 60 20 80; x_conf 98">P</span>
        </span></span></body></html>"""
        self.assertEqual(hocr_characters(payload, (100, 200, 300, 300), (1000, 500), (400, 200)), [
            {'text': 'M', 'line': 0, 'bbox': [.12, .42, .14, .44]},
            {'text': 'a', 'line': 0, 'bbox': [.14, .42, .15, .44]},
            {'text': 'P', 'line': 1, 'bbox': [.1, .46, .11, .48]},
        ])
