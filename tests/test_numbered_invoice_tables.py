from io import BytesIO
from time import monotonic
from types import SimpleNamespace
from unittest.mock import patch
import unittest

from PIL import Image

from research.data.shared_ocr import SharedOCR, Word
from services.extraction.numbered_tables import numbered_table_rows


def word(text, x, y, width=.04):
    return Word(text, (x, y, x + width, y + .012))


class NumberedInvoiceTablesTests(unittest.TestCase):
    def setUp(self):
        self.job = SimpleNamespace(content=b'', media_type='image/png')
        words = [
            word('#', .08, .25, .01), word('Description', .26, .25, .1),
            word('Price', .48, .25), word('Qty', .65, .25), word('Total', .85, .25),
        ]
        for reference, y in enumerate([.31, .38, .45], 1001):
            words.extend([word(str(reference), .08, y), word('Part', .26, y)])
        self.ocr = SharedOCR((tuple(words),), 'test')
        self.cells = {
            'line_item_description': tuple(item for y in [.31, .38, .45]
                                           for item in (word('Mounting', .26, y), word('bracket', .26, y + .022))),
            'line_item_unit_price_gross': tuple(word('$20.00', .49, y + .015) for y in [.31, .38, .45]),
            'line_item_quantity': tuple(word('3', .66, y + .015) for y in [.31, .38, .45]),
            'line_item_amount_gross': tuple(word('$60.00', .87, y + .015) for y in [.31, .38, .45]),
        }

    def run_pass(self):
        def images(*_args):
            with BytesIO() as buffer, Image.new('RGB', (20, 20)) as image:
                image.save(buffer, format='PNG')
                yield buffer.getvalue(), 20, 20

        with patch('services.extraction.numbered_tables.page_images', images), patch(
            'services.extraction.numbered_tables._crop_words',
            side_effect=lambda image, column, top, bottom, deadline: self.cells[column.label],
        ):
            return numbered_table_rows(self.job, self.ocr, [], monotonic() + 20)

    def test_groups_wrapped_descriptions_and_keeps_printed_values_and_sources(self):
        rows = self.run_pass()
        self.assertEqual(len(rows), 3)
        fields = {field['label']: field for field in rows[1]['fields']}
        self.assertEqual(fields['line_item_reference']['value'], '1002')
        self.assertEqual(fields['line_item_description']['value'], 'Mounting bracket')
        self.assertEqual(fields['line_item_quantity']['value'], '3')
        self.assertEqual(fields['line_item_unit_price_gross']['printedValue'], '$20.00')
        self.assertEqual(fields['line_item_amount_gross']['value'], '60.00')
        self.assertEqual(fields['line_item_description']['source']['bbox'][3], .38 + .022 + .012)

    def test_declines_reread_when_a_printed_amount_disagrees(self):
        last = word('$50.00', .87, .465)
        self.cells['line_item_amount_gross'] = (*self.cells['line_item_amount_gross'][:2], last)
        self.assertIsNone(self.run_pass())
