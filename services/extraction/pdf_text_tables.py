"""Recover line items from selectable PDF text on pages missed by raster OCR."""
import re
from time import monotonic

import pymupdf

from research.baseline.line_item_rules import page_items
from research.data.invoice_labels import AMOUNT, DESCRIPTION
from research.data.shared_ocr import SharedOCR, Word

from .predictions import _field
from .printed_amounts import printed_amounts
from .printed_labels import printed_labels


BALANCE_FORWARD = re.compile(r'(?:balance\s+)?(?:brought|carried)\s+forward\s*:?', re.I)


def _native_words(page) -> tuple[Word, ...]:
    bounds = page.rect
    words = []
    for x0, y0, x1, y1, text, *_ in page.get_text('words'):
        box = (pymupdf.Rect(x0, y0, x1, y1) * page.rotation_matrix) & bounds
        if not box.is_empty:
            normalized = (box.x0 / bounds.width, box.y0 / bounds.height,
                          box.x1 / bounds.width, box.y1 / bounds.height)
            words.append(Word(text, normalized, len(words)))
    return tuple(words)


def recover_pdf_text_rows(job, record: dict, deadline: float) -> list[dict]:
    existing = record['lineItems']
    page_count = record['pageCount']
    if job.media_type != 'application/pdf' or page_count < 2 or monotonic() >= deadline:
        return existing

    occupied = {field['source']['pageIndex'] for row in existing for field in row['fields']}
    empty_pages = sorted(set(range(page_count)) - occupied)
    if not empty_pages:
        return existing

    pages = [()] * page_count
    line_items = []
    next_row_id = max((row['id'] for row in existing), default=-1) + 1
    try:
        with pymupdf.open(stream=job.content, filetype='pdf') as document:
            if len(document) != page_count or document.needs_pass:
                return existing
            for page in empty_pages:
                if monotonic() >= deadline:
                    break
                words = _native_words(document[page])
                candidates = [
                    cells for cells in page_items(words)
                    if {DESCRIPTION, AMOUNT} <= cells.keys()
                    and not BALANCE_FORWARD.fullmatch(cells[DESCRIPTION].text.strip())
                ]
                if len(candidates) < 2:
                    continue
                pages[page] = words
                for cells in candidates:
                    row_id = next_row_id + len(line_items)
                    line_items.append({'id': row_id, 'fields': [
                        {'field_id': f'pdf-row-{row_id}-{label}', 'fieldtype': label, 'text': cell.text,
                         'source': {'page_index': page, 'bbox': list(cell.bbox)}}
                        for label, cell in cells.items()
                    ]})
    except (RuntimeError, ValueError):
        # Recovery is optional. A PDF text-layer error must not discard OCR results.
        return existing

    if not line_items:
        return existing
    predictions = {'header_fields': [], 'line_items': line_items}
    native_ocr = SharedOCR(tuple(pages), job.sha256)
    captions = printed_labels(predictions, native_ocr)
    amounts = printed_amounts(predictions, native_ocr)
    recovered = [{'id': row['id'], 'provenance': 'pdf_text',
                  'fields': [_field(field, captions, amounts) for field in row['fields']]}
                 for row in line_items]
    return sorted([*existing, *recovered], key=lambda row: row['fields'][0]['source']['pageIndex'])
