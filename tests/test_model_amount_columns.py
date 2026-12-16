from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from research.data.invoice_labels import AMOUNT, DESCRIPTION
from research.data.shared_ocr import SharedOCR, Word
from tools.invoice_benchmark.export_ipp import main
from tools.invoice_benchmark.model_amount_columns import resolve_model_amount_columns


def make_record(model_fields):
    return {'lineItems': [{'id': 0, 'fields': model_fields}]}


def field(id, label, value, x, y=.35):
    return {'id': id, 'label': label, 'value': value,
            'source': {'pageIndex': 0, 'bbox': [x, y, x + .06, y + .01]}}


def fixture(heading='Total'):
    def word(text, x, y):
        return Word(text, (x, y, x + .05, y + .015))

    return SharedOCR(((
        word('Description', .12, .30), word('Qty', .43, .30), word('Price', .62, .30), word(heading, .86, .30),
        word('Paper', .12, .35), word('2', .44, .35), word('10.00', .63, .35), word('20.00', .87, .35),
        word('Total', .60, .42), word('20.00', .87, .42),
    ),), 'a' * 64)


class ModelAmountColumnsTests(unittest.TestCase):
    def test_keeps_the_model_span_in_the_printed_total_column(self):
        description = field('description', DESCRIPTION, 'Paper', .12)
        price = field('price', AMOUNT, '10.00', .63)
        total = field('total', AMOUNT, '20.00', .87)
        record = make_record([description, price, total])
        updated, resolved = resolve_model_amount_columns(record, fixture())
        self.assertEqual(updated['lineItems'][0]['fields'], [description, total])
        self.assertEqual(resolved, 1)
        self.assertEqual(record['lineItems'][0]['fields'], [description, price, total])

    def test_leaves_conflicting_formats_and_footer_rows_alone(self):
        examples = [
            (fixture('Total USD'), make_record([
                field('price', AMOUNT, '10.00', .63), field('total', AMOUNT, '20.00', .87),
            ])),
            (fixture(), make_record([
                field('price', AMOUNT, '10.00', .63, y=.42), field('total', AMOUNT, '20.00', .87, y=.42),
            ])),
            (fixture(), make_record([
                field('first', AMOUNT, '10.00', .84), field('second', AMOUNT, '20.00', .87),
            ])),
        ]
        for ocr, record in examples:
            self.assertEqual(resolve_model_amount_columns(record, ocr), (record, 0))

    def test_allow_quantity_column_only_when_enabled(self):
        description = field('description', DESCRIPTION, 'Paper', .12)
        quantity = field('quantity', AMOUNT, '2', .44)
        price = field('price', AMOUNT, '10.00', .63)
        total = field('total', AMOUNT, '20.00', .87)
        original = make_record([description, quantity, price, total])
        self.assertEqual(resolve_model_amount_columns(original, fixture()), (original, 0))
        updated, resolved = resolve_model_amount_columns(original, fixture(), include_quantity=True)
        self.assertEqual((updated, resolved), (make_record([description, total]), 1))

    def test_quantity_extension_requires_unique_numeric_total_and_recognized_columns(self):
        quantity = field('quantity', AMOUNT, '2', .44)
        price = field('price', AMOUNT, '10.00', .63)
        total = field('total', AMOUNT, '20.00', .87)
        examples = (
            make_record([quantity, price, total, field('competing', AMOUNT, '30.00', .80)]),
            make_record([quantity, price, field('bad-total', AMOUNT, 'unreadable', .87)]),
            make_record([quantity, price, total, field('text-column', AMOUNT, 'Paper', .12)]),
            make_record([quantity, price, total, field('crosses-boundary', AMOUNT, '17', .50)]),
        )
        for record in examples:
            self.assertEqual(resolve_model_amount_columns(record, fixture(), include_quantity=True), (record, 0))

    def test_export_runs_with_only_the_quantity_switch(self):
        ocr = fixture()
        record = make_record([
            field('quantity', AMOUNT, '2', .44),
            field('price', AMOUNT, '10.00', .63),
            field('total', AMOUNT, '20.00', .87),
        ]) | {'headerFields': []}
        raw = {'method': {'ocr': {'input_sha256': ocr.input_sha256}}}
        worker = SimpleNamespace(JOB_TIMEOUT_SECONDS=30, extract_upload=lambda *args: (raw, record))
        with TemporaryDirectory() as temporary:
            corpus = Path(temporary)
            content = b'synthetic fixture'
            (corpus / 'case.pdf').write_bytes(content)
            (corpus / 'manifest.json').write_text(json.dumps({'documents': [{
                'doc_id': 'case', 'file': 'case.pdf', 'sha256': sha256(content).hexdigest(),
            }]}), encoding='utf-8')
            output = corpus / 'export.json'
            argv = ['export_ipp', '--corpus', temporary, '--output', str(output),
                    '--resolve-quantity-amount-conflicts']
            with (
                patch.dict('sys.modules', {'services.extraction.worker': worker}),
                patch.dict('os.environ', {'EXTRACTION_PIPELINE': 'layoutlmv3'}),
                patch('sys.argv', argv),
                patch('services.extraction.pipeline.configured_extractor', return_value=None),
                patch('services.extraction.ocr.read_upload', return_value=ocr),
                patch('tools.invoice_benchmark.export_ipp.check_output', return_value='tesseract test'),
            ):
                main()
            report = json.loads(output.read_bytes())
        self.assertEqual(report['amount_column_resolution_mode'], 'price-and-quantity')
        self.assertEqual(report['amount_column_resolution_rows'], {'case': 1})
        self.assertEqual(report['documents']['case']['line_items'][0]['amount'], 20.0)
