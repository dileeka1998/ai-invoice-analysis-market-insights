"""Benchmark recovery for a model amount missing its printed thousands group."""
from bisect import bisect_right
from collections import defaultdict
from itertools import pairwise
import re

from research.data.invoice_labels import AMOUNT
from research.data.shared_ocr import covering_box

from .model_amount_columns import recognized_amount_rows


LEADING_GROUP = re.compile(r'[-−+]?\d{1,3}')
THOUSANDS_GROUP = re.compile(r'\d{3}')
FINAL_GROUP = re.compile(r'\d{3}[.,]\d{2}')


def _split_cells(words):
    for row, table in recognized_amount_rows(words):
        boundary = table.boundaries[-1]
        cell = [word for word in row if bisect_right(table.boundaries, word.bbox[2]) == len(table.labels) - 1]
        if len(cell) < 2 or any(word.bbox[0] < boundary for word in cell):
            continue
        if not LEADING_GROUP.fullmatch(cell[0].text) or not FINAL_GROUP.fullmatch(cell[-1].text):
            continue
        if any(not THOUSANDS_GROUP.fullmatch(word.text) for word in cell[1:-1]):
            continue
        if any(
            not 0 <= right.bbox[0] - left.bbox[2] <= min(.012, left.bbox[3] - left.bbox[1], right.bbox[3] - right.bbox[1])
            for left, right in pairwise(cell)
        ):
            continue
        yield cell


def recover_split_model_amounts(record, ocr):
    """Complete anchored OCR amounts within one printed line-total cell."""
    fields = defaultdict(list)
    for row_index, row in enumerate(record['lineItems']):
        for field in row['fields']:
            if field['label'] == AMOUNT:
                fields[field['source']['pageIndex']].append((row_index, field))

    replacements = defaultdict(dict)
    for page, words in enumerate(ocr.pages):
        for cell in _split_cells(words):
            box = covering_box([word.bbox for word in cell])
            fragments = {
                covering_box([word.bbox for word in cell[start:stop]]):
                (' '.join(word.text for word in cell[start:stop]), stop == len(cell))
                for start in range(len(cell)) for stop in range(start + 1, len(cell) + 1)
            }
            nearby = [
                (index, field) for index, field in fields[page]
                if _overlaps(field['source']['bbox'], box)
            ]
            if not nearby or len({index for index, _ in nearby}) != 1:
                continue
            row_index = nearby[0][0]
            candidates = [(field, fragments.get(tuple(field['source']['bbox']))) for _, field in nearby]
            if any(fragment is None or field['value'] != fragment[0] for field, fragment in candidates):
                continue
            anchors = [field for field, (_, is_suffix) in candidates if is_suffix]
            if len(anchors) != 1 or tuple(anchors[0]['source']['bbox']) == box:
                continue
            anchor = anchors[0]
            if any(field.get('printedValue', field['value']) != field['value'] for field, _ in candidates):
                continue
            value = ' '.join(word.text for word in cell)
            merged = {**anchor, 'value': value, 'printedValue': value,
                      'source': {**anchor['source'], 'bbox': list(box)}}
            changed = replacements[row_index]
            for field, _ in candidates:
                changed[field['id']] = merged if field is anchor else None

    rows = []
    for index, row in enumerate(record['lineItems']):
        changed = replacements.get(index)
        if changed:
            updated = [changed.get(field['id'], field) for field in row['fields']]
            row = {**row, 'fields': [field for field in updated if field is not None]}
        rows.append(row)
    return {**record, 'lineItems': rows}, len(replacements)


def _overlaps(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]
