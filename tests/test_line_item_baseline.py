import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from research.baseline.line_item_rules import extract_line_items
from research.baseline.run_invoice_baseline import tuning_ids
from research.data.audit_docile_splits import MANIFESTS
from research.data.shared_ocr import SharedOCR, Word


def row(y, *cells):
    # Put cells on different OCR lines as a column-oriented OCR engine may do.
    return [Word(text, (left, y, right, y + .016), number)
            for number, (text, left, right) in enumerate(cells)]


HEAD = (
    ('Description', .10, .23), ('Qty', .45, .48), ('Unit Price', .61, .69),
    ('Net Amount', .73, .81), ('Gross Amount', .86, .96),
)


class LineItemBaselineTests(unittest.TestCase):
    def test_keeps_wrapped_description_and_skips_missing_quantity_and_net(self):
        first = row(.30, *HEAD) + row(
            .34, ('Paper', .10, .19), ('2.5', .45, .48), ('10.00', .63, .68),
            ('22.00', .75, .80), ('25.00', .90, .95),
        ) + row(.36, ('recycled stock', .10, .24)) + row(
            .40, ('Folders', .10, .20), ('35.00', .90, .95),
        ) + row(.46, ('Grand Total', .10, .25), ('60.00', .90, .95))
        second = row(.25, *HEAD) + row(
            .30, ('Courier', .10, .19), ('1', .45, .48), ('20.00', .63, .68), ('20.00', .9, .95),
        )
        items = extract_line_items(SharedOCR((tuple(first), tuple(second)), 'test'))
        self.assertEqual([item['line_item_id'] for item in items], [0, 1, 2])
        fields = [{field['fieldtype']: field for field in item['fields']} for item in items]
        self.assertEqual({label: field['text'] for label, field in fields[0].items()}, {
            'line_item_description': 'Paper recycled stock', 'line_item_quantity': '2.5',
            'line_item_unit_price_gross': '10.00', 'line_item_amount_gross': '25.00',
        })
        self.assertEqual(fields[0]['line_item_description']['source']['bbox'], [.10, .34, .24, .376])
        self.assertEqual(set(fields[1]), {'line_item_description', 'line_item_amount_gross'})
        self.assertEqual(fields[2]['line_item_amount_gross']['source']['page_index'], 1)

    def test_unheaded_numbers_and_net_only_tables_are_not_gross(self):
        words = row(.20, ('Invoice No', .10, .25), ('100', .50, .54)) + row(
            .40, ('Description', .10, .25), ('Net Amount', .80, .93),
        ) + row(.44, ('Paper', .10, .22), ('50.00', .80, .93))
        self.assertEqual(extract_line_items(SharedOCR((tuple(words),), 'test')), [])

    def test_tuning_guard_rejects_reserved_id_before_scoring(self):
        with TemporaryDirectory() as temporary:
            folder = Path(temporary)
            manifests = folder / 'manifests'
            manifests.mkdir()
            for split, documents in {
                'released': ['fitting', 'tuning'], 'reserved': ['held'],
                'eligible': ['fitting', 'held'], 'fitting': ['fitting'],
                'tuning': ['held'], 'pilot': ['fitting'],
            }.items():
                (manifests / f'{MANIFESTS[split]}.json').write_text(json.dumps(documents), encoding='utf-8')
            archive = folder / 'fixture.zip'
            with ZipFile(archive, 'w') as dataset:
                dataset.writestr('train.json', '["fitting", "tuning"]')
                dataset.writestr('val.json', '["held"]')
            with ZipFile(archive) as dataset, self.assertRaisesRegex(ValueError, 'eligible released training'):
                tuning_ids(folder, dataset)
