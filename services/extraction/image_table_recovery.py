"""Retry numbered tables on image uploads with mixed text polarity."""
from contextlib import closing
from decimal import Decimal
from hashlib import sha256
from io import BytesIO
from subprocess import CalledProcessError
from time import monotonic

from PIL import Image, ImageChops, ImageFilter, ImageOps

from research.baseline.header_rules import AMOUNT_VALUE
from research.baseline.line_item_rules import find_table, vertical_centre, visual_rows
from research.data.invoice_labels import AMOUNT, QUANTITY
from research.data.shared_ocr import SharedOCR, Word

from .numbered_tables import REFERENCE_HEADER, REFERENCE_VALUE, TABLE_FIELDS, _number, numbered_table_rows
from .ocr import ExtractionDeadline, InvalidDocument, ocr_tsv, page_images, words_from_tsv


def _contrast_image(png: bytes) -> bytes:
    with Image.open(BytesIO(png)) as image:
        gray = image.convert('L')
    # Estimate local shading at lower resolution so both light and dark text can stand out.
    reduced = gray.resize((max(1, gray.width // 5), max(1, gray.height // 5)))
    background = reduced.filter(ImageFilter.MedianFilter(15)).resize(gray.size, Image.Resampling.BILINEAR)
    difference = ImageChops.difference(gray, background)
    normalized = ImageOps.invert(difference.point(lambda value: min(255, max(0, value - 14) * 4)))
    with BytesIO() as buffer:
        normalized.save(buffer, format='PNG')
        return buffer.getvalue()


def _augment_references(ocr: SharedOCR, contrasted: tuple[Word, ...], existing: list[dict]) -> SharedOCR | None:
    headers = [row for row in visual_rows(ocr.pages[0])
               if (table := find_table(row)) is not None and set(table.labels) == TABLE_FIELDS]
    if len(headers) != 1:
        return None
    header = headers[0]
    left = header[0].bbox[0]
    header_y = vertical_centre(header[0])
    reference_headers = [word for word in contrasted if word.bbox[2] < left
                         and abs(vertical_centre(word) - header_y) <= .012 and REFERENCE_HEADER.fullmatch(word.text)]
    if len(reference_headers) != 1:
        return None
    reference = reference_headers[0]
    right = (reference.bbox[2] + left) / 2
    anchors = []
    for row in existing:
        amounts = [field['source']['bbox'] for field in row['fields'] if field['label'] == AMOUNT]
        if len(amounts) != 1:
            return None
        top = amounts[0][1]
        candidates = [word for word in contrasted if word.bbox[2] < right
                      and abs(word.bbox[1] - top) <= .012 and REFERENCE_VALUE.fullmatch(word.text)]
        if len(candidates) != 1:
            return None
        anchors.append(candidates[0])
    if len(set(anchors)) != len(existing):
        return None
    return SharedOCR((tuple([reference, *header, *anchors]),), ocr.input_sha256)


def recover_image_table(job, existing: list[dict], deadline: float, *, ocr: SharedOCR | None = None) -> list[dict]:
    if job.media_type not in {'image/jpeg', 'image/png'}:
        return existing
    if existing and (ocr is None or len(ocr.pages) != 1 or len(existing) < 3
                     or any(field['label'] == QUANTITY for row in existing for field in row['fields'])):
        return existing

    local_deadline = min(deadline - 1, monotonic() + 15)
    if monotonic() >= local_deadline:
        return existing

    try:
        with closing(page_images(job.content, job.media_type)) as images:
            png, width, height = next(images)
        normalized = _contrast_image(png)
        tsv = ocr_tsv(normalized, local_deadline)
        words = words_from_tsv(tsv, width, height)
        located = _augment_references(ocr, words, existing) if existing and ocr is not None else SharedOCR(
            (words,), sha256(normalized).hexdigest(),
        )
        # Use the normalized image only for locating the printed columns and references.
        # The numbered-table reader checks the cells on the original image.
        rows = (numbered_table_rows(job, located, existing, local_deadline, reuse_amounts=bool(existing))
                if located is not None else None)
    except (ExtractionDeadline, InvalidDocument, CalledProcessError, OSError):
        return existing

    return [{**row, 'provenance': 'image_ocr_retry'} for row in rows] if rows else existing


def _printed_table_total(words: tuple[Word, ...], rows: list[dict]) -> dict | None:
    amounts = [field for row in rows for field in row['fields'] if field['label'] == AMOUNT]
    if len(amounts) != len(rows) or not amounts:
        return None
    bottom = max(field['source']['bbox'][3] for row in rows for field in row['fields'])
    expected = sum((_number(field['value']) for field in amounts), Decimal(0))
    matches = []
    for label in words:
        if label.text.casefold().rstrip(':') != 'total' or not bottom < label.bbox[1] < bottom + .13:
            continue
        near = [word for word in words if abs(vertical_centre(word) - vertical_centre(label)) <= .013]
        if any(0 <= label.bbox[0] - word.bbox[2] <= .025 and word.text.casefold() in {'sub', 'tax', 'net'}
               for word in near):
            continue
        for word in near:
            if not 0 <= word.bbox[0] - label.bbox[2] <= .18:
                continue
            amount = AMOUNT_VALUE.fullmatch(word.text)
            if amount and _number(amount['value']) == expected:
                matches.append({'id': 'image-footer-grand-total', 'label': 'amount_total_gross',
                                'printedLabel': label.text, 'value': amount['value'].strip(), 'printedValue': word.text,
                                'source': {'pageIndex': 0, 'bbox': list(word.bbox)}})
    return matches[0] if len(matches) == 1 else None


def recover_image_grand_total(job, record: dict, deadline: float) -> None:
    if (job.media_type not in {'image/jpeg', 'image/png'}
            or any(field['label'] == 'amount_total_gross' for field in record['headerFields'])
            or not record['lineItems']
            or not all(row.get('provenance') == 'image_ocr_retry' for row in record['lineItems'])):
        return
    local_deadline = min(deadline - 1, monotonic() + 8)
    if monotonic() >= local_deadline:
        return
    try:
        with closing(page_images(job.content, job.media_type)) as images:
            png, width, height = next(images)
        words = words_from_tsv(ocr_tsv(_contrast_image(png), local_deadline), width, height)
    except (ExtractionDeadline, InvalidDocument, CalledProcessError, OSError):
        return
    if total := _printed_table_total(words, record['lineItems']):
        record['headerFields'].append(total)
