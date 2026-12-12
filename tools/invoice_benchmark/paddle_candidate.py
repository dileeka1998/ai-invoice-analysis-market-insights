"""Map PP-StructureV3 table HTML into the comparison record."""
from hashlib import sha256
from html.parser import HTMLParser
from importlib.metadata import version
from io import BytesIO
import re
from time import monotonic
from unittest.mock import patch

from PIL import Image

from research.baseline.line_item_rules import FOOTER, HEADINGS
from research.data.invoice_labels import AMOUNT, DESCRIPTION, PRICE, QUANTITY
from research.data.shared_ocr import SharedOCR, Word


ALLOWED = {DESCRIPTION, PRICE, QUANTITY, AMOUNT}
REFERENCE = 'line_item_reference'
MAX_PADDLE_EDGE = 1400


class TableRows(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows = []
        self.row = None
        self.cell = None
        self.has_spans = False

    def handle_starttag(self, tag, attrs):
        if tag == 'tr':
            self.row = []
        elif tag in {'td', 'th'} and self.row is not None:
            self.has_spans |= any(name in ('rowspan', 'colspan') and value != '1' for name, value in attrs)
            self.cell = []
        elif tag == 'br' and self.cell is not None:
            self.cell.append(' ')

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in {'td', 'th'} and self.cell is not None:
            self.row.append(' '.join(''.join(self.cell).split()))
            self.cell = None
        elif tag == 'tr' and self.row is not None:
            self.rows.append(self.row)
            self.row = None


def _column(heading):
    if re.fullmatch(r'\s*(?:#|no\.?|item no\.?|item code|product code|sku)\s*', heading, re.I):
        return REFERENCE
    value = HEADINGS.get(tuple(re.findall(r'[a-z0-9]+', heading.casefold())))
    return value if value in ALLOWED else None


def table_records(html):
    parser = TableRows()
    parser.feed(html)
    if parser.has_spans:
        return []
    columns = []
    records = []
    for row in parser.rows:
        if not columns:
            found = [_column(heading) for heading in row]
            if DESCRIPTION in found and AMOUNT in found and len(set(filter(None, found))) == sum(bool(key) for key in found):
                columns = found
            continue
        if len(row) != len(columns) or FOOTER.match(' '.join(cell for cell in row if cell)):
            continue
        if [_column(heading) for heading in row] == columns:
            continue
        if not any(row[index] for index, label in enumerate(columns) if label in ALLOWED):
            continue
        records.append({'fields': [{'label': label, 'value': cell}
                                   for label, cell in zip(columns, row) if label and cell]})
    return records


def _page_words(results, width, height):
    words = []
    for index, (text, polygon) in enumerate(zip(results.get('rec_texts', []), results.get('rec_polys', []), strict=True)):
        if not text.strip():
            continue
        x, y = zip(*polygon)
        box = max(0.0, min(x) / width), max(0.0, min(y) / height), min(1.0, max(x) / width), min(1.0, max(y) / height)
        if box[0] < box[2] and box[1] < box[3]:
            words.append(Word(text.strip(), box, index))
    return tuple(words)


def create_invoice_pipeline(factory, settings):
    if version('paddlex') != '3.3.13' or settings['use_chart_recognition']:
        return factory(**settings)

    from paddlex.inference.pipelines.layout_parsing.pipeline_v2 import _LayoutParsingPipelineV2

    from paddlex.inference.pipelines.table_recognition.pipeline_v2 import _TableRecognitionPipelineV2

    create_layout_model = _LayoutParsingPipelineV2.create_model
    create_table_model = _TableRecognitionPipelineV2.create_model

    def without_chart(pipeline, config, *args, **kwargs):
        # PaddleX 3.3.13 eagerly creates this model even when chart inference is disabled.
        if config.get('module_name') == 'chart_recognition' and not pipeline.use_chart_recognition:
            return None
        return create_layout_model(pipeline, config, *args, **kwargs)

    def without_cell_detectors(pipeline, config, *args, **kwargs):
        # Both structure models run end to end, which bypasses these detectors.
        if config.get('model_name') in {'RT-DETR-L_wired_table_cell_det', 'RT-DETR-L_wireless_table_cell_det'}:
            return None
        return create_table_model(pipeline, config, *args, **kwargs)

    with (
        patch.object(_LayoutParsingPipelineV2, 'create_model', without_chart),
        patch.object(_TableRecognitionPipelineV2, 'create_model', without_cell_detectors),
    ):
        return factory(**settings)


class PaddleCandidate:
    def __init__(self):
        from paddleocr import PPStructureV3

        settings = {
            'device': 'cpu', 'cpu_threads': 2, 'enable_mkldnn': False,
            'use_doc_orientation_classify': False, 'use_doc_unwarping': False,
            'use_textline_orientation': False, 'use_seal_recognition': False,
            'use_formula_recognition': False, 'use_chart_recognition': False, 'use_region_detection': False,
        }
        self.pipeline = create_invoice_pipeline(PPStructureV3, settings)

    def read_pages(self, job, targets=None):
        import numpy as np

        from services.extraction.ocr import page_images

        for page_index, (png, _, _) in enumerate(page_images(job.content, job.media_type)):
            if targets is not None and page_index not in targets:
                continue
            digest = sha256()
            with Image.open(BytesIO(png)) as image:
                image.thumbnail((MAX_PADDLE_EDGE, MAX_PADDLE_EDGE), Image.Resampling.LANCZOS)
                width, height = image.size
                pixels = np.asarray(image.convert('RGB'))[:, :, ::-1].copy()
            digest.update(f'{width}:{height}:'.encode())
            digest.update(pixels.tobytes())
            [page] = self.pipeline.predict(
                pixels, text_det_limit_side_len=960, text_det_limit_type='max',
                use_table_orientation_classify=False,
                use_e2e_wired_table_rec_model=True, use_e2e_wireless_table_rec_model=True,
            )
            serialized = page.json
            result = serialized.get('res', serialized)
            words = _page_words(result['overall_ocr_res'], width, height)
            rows = [row for table in result['table_res_list'] for row in table_records(table['pred_html'])]
            yield page_index, words, rows, digest.digest()

    def __call__(self, job):
        from services.extraction.predictions import extract, initial_record

        rows, pages = [], []
        digest = sha256()
        for _, words, page_rows, page_digest in self.read_pages(job):
            pages.append(words)
            rows.extend(page_rows)
            digest.update(page_digest)
        ocr = SharedOCR(tuple(pages), digest.hexdigest())
        raw = extract(job, monotonic(), 'pp-structurev3', ocr=ocr)
        record = initial_record(raw, ocr)
        record['lineItems'] = rows
        return record, sum(map(len, pages))
