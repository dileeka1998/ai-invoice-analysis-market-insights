"""Optional, source-backed recovery for a single numbered invoice table."""
from contextlib import closing
from decimal import Decimal, InvalidOperation
from io import BytesIO
from itertools import pairwise
from statistics import median
from subprocess import CalledProcessError
from time import monotonic

from PIL import Image

from research.baseline.header_rules import AMOUNT_VALUE, Line
from research.baseline.line_item_rules import FOOTER, visual_rows
from research.data.invoice_labels import AMOUNT, DESCRIPTION, PRICE, QUANTITY
from research.data.shared_ocr import Word

from .image_table_recovery import _printed_table_total
from .numbered_tables import REFERENCE_VALUE, TABLE_FIELDS, _columns, _crop_words, _field, _number
from .ocr import ExtractionDeadline, InvalidDocument, ocr_tsv, page_images, words_from_tsv
from .ocr_preprocessing import normalize_shading


def _references(lines, header_bottom, right):
    anchors = []
    footer = 1.0
    for line in lines:
        if min(w.bbox[1] for w in line) <= header_bottom:
            continue
        if FOOTER.match(Line.from_words(line).text):
            footer = min(w.bbox[1] for w in line)
            break
        anchors.extend(w for w in line if w.bbox[2] < right and REFERENCE_VALUE.fullmatch(w.text))
    return anchors, footer


def _bands(words, existing, original=()):
    # Both passes use the same pixels. One can see a shaded header while the
    # other sees isolated row numbers. Never combine different tables.
    passes = [visual_rows(tokens) for tokens in (words, original)]
    headers = [(max(w.bbox[3] for w in line), cols)
               for lines in passes for line in lines if (cols := _columns(line))]
    if not headers:
        return None
    header_bottom, columns = headers[0]
    for bottom, other in headers[1:]:
        if abs(bottom - header_bottom) > .01 or any(
                a.label != b.label or abs(a.right - b.right) > .02 for a, b in zip(columns, other)):
            return None
    readings = [_references(lines, header_bottom, columns[0].right) for lines in passes]
    anchors = max((a for a, _ in readings), key=len)
    footer = min(y for _, y in readings)
    if len(anchors) < max(3, len(existing)):
        return None
    ids = [int(w.text.rstrip('.)')) for w in anchors]
    if any(b != a + 1 for a, b in pairwise(ids)):
        return None
    positions = {value: anchor.bbox[1] for value, anchor in zip(ids, anchors)}
    for references, _ in readings:
        for word in references:
            y = positions.get(int(word.text.rstrip('.)')))
            if y is None or abs(y - word.bbox[1]) > .01:
                return None
    steps = [b.bbox[1] - a.bbox[1] for a, b in pairwise(anchors)]
    gap = median(steps)
    if not .012 <= gap <= .16 or any(not .65 * gap <= step <= 1.5 * gap for step in steps):
        return None
    # Allow the first description line to start a little above its printed ID.
    starts = [w.bbox[1] - .15 * gap for w in anchors]
    end = min(footer, anchors[-1].bbox[1] + .85 * gap)
    if starts[0] <= header_bottom or end <= anchors[-1].bbox[3]:
        return None
    if any(not starts[0] <= f['source']['bbox'][1] < end for row in existing for f in row['fields']):
        return None
    return columns, anchors, [*starts, end]


def _inside(box, col, top, bottom):
    return (col.left <= (box[0] + box[2]) / 2 < col.right
            and top <= (box[1] + box[3]) / 2 < bottom)


def _decimal(label, value):
    if label == QUANTITY:
        return Decimal(value.replace('−', '-').replace(',', '.').replace(' ', ''))
    return _number(value)


def _cell(index, col, top, bottom, words, candidates):
    cell = [w for w in words if _inside(w.bbox, col, top, bottom)]
    field = _field(index, col, cell)
    if col.label == DESCRIPTION:
        return field
    # LayoutLMv3 can supply a missing numeric cell, but only within its own
    # printed column and row. Ignore its predicted row IDs.
    choices = []
    for prediction in candidates:
        box = prediction['source']['bbox']
        if prediction['fieldtype'] != col.label or not _inside(box, col, top, bottom):
            continue
        if box[1] < top or box[3] > bottom or box[0] < col.left or box[2] > col.right:
            continue
        candidate = _field(index, col, [Word(prediction['text'], tuple(box))])
        if candidate:
            choices.append({**candidate, 'confidence': prediction['confidence']})
    if not choices:
        return field
    if len(choices) > 1:
        return None
    choice = choices[0]
    if field and _decimal(col.label, field['value']) != _decimal(col.label, choice['value']):
        return None
    return choice


def _read_rows(png, geometry, words, layout, deadline):
    columns, anchors, edges = geometry
    candidates = [f for row in layout for f in row['fields'] if (f['confidence']['value'] or 0) >= .99]
    with Image.open(BytesIO(png)) as image:
        sources = {col.label: _crop_words(image, col, edges[0], edges[-1], deadline)
                   if col.label in (DESCRIPTION, QUANTITY) else words for col in columns[1:]}
    rows = []
    for index, (top, bottom) in enumerate(pairwise(edges)):
        fields = [_field(index, columns[0], [anchors[index]])]
        for col in columns[1:]:
            field = _cell(index, col, top, bottom, sources[col.label], candidates)
            if not field:
                return None
            fields.append(field)
        values = {f['label']: _decimal(f['label'], f['value']) for f in fields
                  if f['label'] in (PRICE, AMOUNT, QUANTITY)}
        if abs(values[QUANTITY] * values[PRICE] - values[AMOUNT]) > Decimal('0.01'):
            return None
        rows.append({'id': index, 'fields': fields, 'provenance': 'ensemble_table'})
    return rows


def enhance(job, ocr, original, layout, deadline):
    """Return a separate review record. Never rewrite a frozen prediction or comparison."""
    result = {**original, 'pipeline': 'ensemble-plus', 'tableRecovery': 'unavailable'}
    existing = original['lineItems']
    if existing and all(TABLE_FIELDS <= {f['label'] for f in row['fields'] if f['value'].strip()}
                        for row in existing):
        return {**result, 'tableRecovery': 'unchanged'}
    limit = min(monotonic() + 20, deadline - 2)
    if len(ocr.pages) != 1 or monotonic() >= limit:
        return result
    try:
        with closing(page_images(job.content, job.media_type)) as images:
            png, width, height = next(images)
        located = words_from_tsv(ocr_tsv(png, limit, psm='6'), width, height)
        geometry = _bands(located, existing, ocr.pages[0])
        if not geometry:
            return result
        rows = _read_rows(png, geometry, ocr.pages[0], layout, limit)
        if not rows:
            return {**result, 'tableRecovery': 'conflict'}
        result.update(lineItems=rows, tableRecovery='recovered')
        totals = [f for f in original['headerFields'] if f['label'] == 'amount_total_gross']
        if totals:
            expected = sum(_number(f['value']) for row in rows for f in row['fields'] if f['label'] == AMOUNT)
            for field in totals:
                amount = AMOUNT_VALUE.fullmatch(field['value'])
                if amount and _number(amount['value']) != expected:
                    result['tableRecovery'] = 'total-mismatch'
        elif monotonic() < limit:
            # Only add an independently read printed total that agrees with the rows.
            total = _printed_table_total(ocr.pages[0], rows)
            if total is None:
                normalized = words_from_tsv(ocr_tsv(normalize_shading(png), limit), width, height)
                total = _printed_table_total(normalized, rows)
            if total:
                result['headerFields'] = [*original['headerFields'], total]
    except (ExtractionDeadline, InvalidDocument, CalledProcessError, OSError, InvalidOperation):
        # A failed optional retry must not discard the completed base inference.
        return result
    return result
