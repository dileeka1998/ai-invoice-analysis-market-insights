"""Discover explicit document label-value pairs outside extracted line items."""
from collections import defaultdict
from itertools import groupby
import re
import unicodedata

from research.baseline.header_rules import Line
from research.data.shared_ocr import Box, SharedOCR, covering_box


PAIR = re.compile(r"^(?P<label>[^\W\d_][\w .%#()/'&-]{0,59}\s*[:：])\s*(?P<value>\S.{0,249})$")
EMAIL_ADDRESS = re.compile(r'[^\s@]+@[^\s@]+\.[^\s@]+')
STANDARD_FIELDS = {
    'client': 'customer_name',
    'client_name': 'customer_name',
    'customer': 'customer_name',
    'customer_name': 'customer_name',
    'buyer_name': 'customer_name',
    'due_date': 'date_due',
    'payment_due_date': 'date_due',
}


def _overlap(first: Box, second: Box) -> bool:
    return min(first[2], second[2]) > max(first[0], second[0]) and min(first[3], second[3]) > max(first[1], second[1])


def _label_key(label: str) -> str:
    normalized = unicodedata.normalize('NFKC', label).casefold()
    return re.sub(r'[^\w]+', '_', normalized).strip('_')


def _in_table(box: Box, ranges: list[tuple[float, float]]) -> bool:
    return any(top < box[3] and bottom > box[1] for top, bottom in ranges)


def _address_value(
    text: str, value_box: Box, label_line: Line, page_lines: list[Line],
    table_ranges: list[tuple[float, float]], known_boxes: list[Box],
) -> tuple[str, Box]:
    parts = [text]
    boxes = [value_box]
    height = label_line.bbox[3] - label_line.bbox[1]
    max_gap = min(.025, max(.01, height * 1.5))
    alignment = min(.04, max(.016, height * 2))
    previous_bottom = label_line.bbox[3]
    anchors = (label_line.bbox[0], value_box[0])

    for line in sorted(page_lines, key=lambda entry: (entry.bbox[1], entry.bbox[0])):
        left, top, _, bottom = line.bbox
        if top < label_line.bbox[3] or min(abs(left - anchor) for anchor in anchors) > alignment:
            continue
        if top - previous_bottom > max_gap or len(parts) >= 5:
            break
        if (':' in line.text or '：' in line.text or EMAIL_ADDRESS.fullmatch(line.text)
                or re.fullmatch(r'(?:\+\d|\(\d{2,4}\))[-.\s\d]{6,}', line.text)
                or _in_table(line.bbox, table_ranges)
                or any(_overlap(line.bbox, box) for box in known_boxes)
                or not any(char.isalnum() for char in line.text)
                or sum(len(part) for part in parts) + len(line.text) > 250):
            break
        parts.append(line.text)
        boxes.append(line.bbox)
        previous_bottom = bottom

    return '\n'.join(parts), covering_box(boxes)


def discovered_fields(ocr: SharedOCR, headers: list[dict], line_items: list[dict]) -> list[dict]:
    saved_sources = defaultdict(list)
    for field in headers:
        source = field['source']
        saved_sources[source['pageIndex']].append(tuple(source['bbox']))

    table_ranges = defaultdict(list)
    for row in line_items:
        row_boxes = defaultdict(list)
        for field in row['fields']:
            source = field['source']
            row_boxes[source['pageIndex']].append(source['bbox'])
        for page, boxes in row_boxes.items():
            table_ranges[page].append((min(box[1] for box in boxes), max(box[3] for box in boxes)))

    discovered = []
    for page, words in enumerate(ocr.pages):
        lines = [Line.from_words(list(entries)) for _, entries in groupby(words, key=lambda word: word.line_index)]
        for index, line in enumerate(lines):
            match = PAIR.fullmatch(line.text)
            if match is None or match['value'].startswith('//'):
                continue
            box = line.box_for(*match.span('value'))
            if _in_table(box, table_ranges[page]):
                continue
            if any(_overlap(box, existing) for existing in saved_sources[page]):
                continue
            key = _label_key(match['label'])
            value = match['value']
            if key.split('_')[-1] == 'address':
                value, box = _address_value(value, box, line, lines, table_ranges[page], saved_sources[page])
            discovered.append({
                'id': f'printed-{page}-{index}',
                'label': STANDARD_FIELDS.get(key, f'printed_{key}'),
                'printedLabel': match['label'],
                'value': value,
                'source': {'pageIndex': page, 'bbox': list(box)},
            })
    return discovered
