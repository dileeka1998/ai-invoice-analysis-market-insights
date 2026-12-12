from io import BytesIO
from time import monotonic
from types import SimpleNamespace
from unittest.mock import patch
import unittest

from PIL import Image, ImageDraw

from services.extraction.image_table_recovery import _contrast_image, recover_image_table


class ImageTableRecoveryTests(unittest.TestCase):
    def test_contrast_normalization_preserves_coordinates_for_both_polarities(self):
        with Image.new('L', (180, 120), 155) as image, BytesIO() as buffer:
            draw = ImageDraw.Draw(image)
            draw.rectangle((40, 57, 53, 63), fill=245)
            draw.rectangle((118, 57, 131, 63), fill=55)
            image.save(buffer, 'PNG')
            with Image.open(BytesIO(_contrast_image(buffer.getvalue()))) as normalized:
                self.assertEqual(normalized.size, image.size)
                self.assertLess(normalized.getpixel((46, 60)), 80)
                self.assertLess(normalized.getpixel((123, 60)), 80)
                self.assertGreater(normalized.getpixel((89, 60)), 240)

    def test_uses_original_job_for_numbered_cell_validation(self):
        job = SimpleNamespace(media_type='image/jpeg', content=b'original')
        prefix = 'services.extraction.image_table_recovery'

        def original_page(*_):
            yield b'original', 100, 200

        with (
            patch(f'{prefix}.page_images', side_effect=original_page),
            patch(f'{prefix}._contrast_image', return_value=b'normalized'),
            patch(f'{prefix}.ocr_tsv', return_value=b''),
            patch(f'{prefix}.numbered_table_rows', return_value=[{'id': 0, 'fields': []}]) as reader,
        ):
            rows = recover_image_table(job, [], monotonic() + 20)
        self.assertIs(reader.call_args.args[0], job)
        self.assertEqual(rows, [{'id': 0, 'fields': [], 'provenance': 'image_ocr_retry'}])

    def test_keeps_existing_rows_and_skips_pdfs(self):
        rows = [{'id': 4}]
        self.assertIs(recover_image_table(SimpleNamespace(media_type='image/png'), rows, monotonic() + 20), rows)
        empty = []
        self.assertIs(recover_image_table(SimpleNamespace(media_type='application/pdf'), empty, monotonic() + 20), empty)
