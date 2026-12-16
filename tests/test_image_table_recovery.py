from io import BytesIO
from time import monotonic
from types import SimpleNamespace
from unittest.mock import patch
import unittest

from PIL import Image, ImageDraw

from research.data.invoice_labels import AMOUNT, DESCRIPTION, PRICE, QUANTITY
from research.data.shared_ocr import SharedOCR, Word
from services.extraction.image_table_recovery import _printed_table_total, recover_image_table
from services.extraction.ocr_preprocessing import normalize_shading


class ImageTableRecoveryTests(unittest.TestCase):
    def test_reads_offset_footer_total_only_when_it_matches_the_rows(self):
        rows = [{'fields': [{'label': AMOUNT, 'value': '125', 'source': {'bbox': [.8, .58, .85, .60]}}]},
                {'fields': [{'label': AMOUNT, 'value': '75', 'source': {'bbox': [.8, .63, .85, .65]}}]}]
        label = Word('Total', (.68, .72, .74, .73))
        amount = Word('200', (.82, .713, .87, .726))
        result = _printed_table_total((label, amount), rows)
        self.assertEqual(result['value'], '200')
        self.assertEqual(result['source']['bbox'], list(amount.bbox))
        self.assertIsNone(_printed_table_total((label, Word('20', amount.bbox)), rows))

    def test_contrast_normalization_preserves_coordinates_for_both_polarities(self):
        with Image.new('L', (180, 120), 155) as image, BytesIO() as buffer:
            draw = ImageDraw.Draw(image)
            draw.rectangle((40, 57, 53, 63), fill=245)
            draw.rectangle((118, 57, 131, 63), fill=55)
            image.save(buffer, 'PNG')
            with Image.open(BytesIO(normalize_shading(buffer.getvalue()))) as normalized:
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
            patch(f'{prefix}.normalize_shading', return_value=b'normalized'),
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

    def test_recovers_quantities_and_row_boundaries_on_a_partially_read_grid(self):
        def word(text, x, y):
            return Word(text, (x, y, x + .04, y + .012))

        def field(label, value, x, y):
            return {'id': f'{label}-{y}', 'label': label, 'value': value,
                    'source': {'pageIndex': 0, 'bbox': [x, y, x + .04, y + .012]}}

        ys = [.30, .37, .44]
        header = tuple(word(label, x, .25) for label, x in
                       [('Description', .25), ('Qty', .46), ('Price', .60), ('Total', .80)])
        ocr = SharedOCR((header,), 'test')
        augmented = (word('ID', .08, .25), *(word(str(i + 1), .08, y) for i, y in enumerate(ys)))
        existing = [{'id': i, 'fields': [field(PRICE, '20', .60, y), field(AMOUNT, str(quantity * 20), .80, y)]}
                    for i, (y, quantity) in enumerate(zip(ys, (2, 4, 3)))]
        crops = {DESCRIPTION: tuple(word('Part', .25, y) for y in ys),
                 QUANTITY: tuple(word(str(qty), .46, y) for qty, y in zip((2, 4, 3), ys))}

        def pages(*_):
            with Image.new('RGB', (20, 20)) as image, BytesIO() as buffer:
                image.save(buffer, 'PNG')
                yield buffer.getvalue(), 20, 20

        with (patch('services.extraction.image_table_recovery.page_images', pages),
              patch('services.extraction.image_table_recovery.ocr_tsv', return_value=b''),
              patch('services.extraction.image_table_recovery.words_from_tsv', return_value=augmented),
              patch('services.extraction.numbered_tables.page_images', pages),
              patch('services.extraction.numbered_tables._crop_words',
                    side_effect=lambda _image, column, *_args: crops[column.label])):
            job = SimpleNamespace(media_type='image/jpeg', content=b'')
            result = recover_image_table(job, existing, monotonic() + 20, ocr=ocr)
            self.assertEqual([next(field['value'] for field in row['fields'] if field['label'] == QUANTITY)
                              for row in result], ['2', '4', '3'])
            self.assertIs(result[0]['fields'][-1], existing[0]['fields'][-1])
            existing[1]['fields'][1]['value'] = '81'
            self.assertIs(recover_image_table(job, existing, monotonic() + 20, ocr=ocr), existing)
