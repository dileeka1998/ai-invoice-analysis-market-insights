"""Discover explicit document label-value pairs outside extracted line items."""
from collections import defaultdict
from dataclasses import replace
from itertools import groupby
import re
import unicodedata

from research.baseline.header_rules import Line
from research.baseline.line_item_rules import visual_rows
from research.data.shared_ocr import Box, SharedOCR, Word, covering_box


PAIR = re.compile(r"^(?P<label>[^\W\d_][\w .%#()/'&-]{0,59}\s*[:：])\s*(?P<value>\S.{0,249})$")
EMAIL_ADDRESS = re.compile(r'[^\s@]+@[^\s@]+\.[^\s@]+')
TERMS_HEADING = re.compile(r'^(?P<label>terms\s*(?:and|&)\s*conditions)(?:\s*[:：]\s*(?P<value>.*))?$', re.I)
TERMS_END = re.compile(r'^(?:page\s+\d+|payment\s+terms\b|sub\s*total\b|grand\s+total\b|thank\s+you\b)', re.I)
STANDARD_FIELDS = {
    'client': 'customer_name',
    'client_name': 'customer_name',
    'customer': 'customer_name',
    'customer_name': 'customer_name',
    'buyer_name': 'customer_name',
    'due_date': 'date_due',
    'payment_due_date': 'date_due',
}


def is_label_start(line: Line, start: int) -> bool:
    if start == 0:
        return True
    preceding = next((box for _, end, box in reversed(line.word_offsets) if end <= start), None)
    return preceding is not None and line.box_for(start, start + 1)[0] - preceding[2] >= .045


def _overlap(first: Box, second: Box) -> bool:
    return min(first[2], second[2]) > max(first[0], second[0]) and min(first[3], second[3]) > max(first[1], second[1])


def _label_key(label: str) -> str:
    normalized = unicodedata.normalize('NFKC', label).casefold()
    return re.sub(r'[^\w]+', '_', normalized).strip('_')


def _in_table(box: Box, ranges: list[tuple[float, float]]) -> bool:
    return any(top < box[3] and bottom > box[1] for top, bottom in ranges)


def separate_header_columns(ocr: SharedOCR) -> SharedOCR:
    pages = []
    for words in ocr.pages:
        segments: list[Word] = []
        line_index = -1
        for _, line in groupby(words, key=lambda word: word.line_index):
            line_index += 1
            previous_right = None
            for word in sorted(line, key=lambda entry: entry.bbox[0]):
                if previous_right is not None and word.bbox[0] - previous_right > .08:
                    line_index += 1
                segments.append(replace(word, line_index=line_index))
                previous_right = word.bbox[2]
        pages.append(tuple(segments))
    return SharedOCR(tuple(pages), ocr.input_sha256)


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


def _terms_value(match: re.Match, heading: Line, words: tuple[Word, ...], table_ranges, known_boxes):
    inline = match['value']
    parts = [inline] if inline else []
    boxes = [heading.box_for(*match.span('value'))] if inline else []
    previous_bottom = heading.bbox[3]
    for row in visual_rows(words):
        segment: list[Word] = []
        for word in row:
            if segment and word.bbox[0] - segment[-1].bbox[2] > .04:
                break
            segment.append(word)
        line = Line.from_words(segment)
        left, top, _, bottom = line.bbox
        if top < heading.bbox[3] or abs(left - heading.bbox[0]) > .04:
            continue
        if (top - previous_bottom > .035 or TERMS_END.match(line.text) or TERMS_HEADING.fullmatch(line.text)
                or PAIR.fullmatch(line.text) or EMAIL_ADDRESS.fullmatch(line.text) or _in_table(line.bbox, table_ranges)
                or any(_overlap(line.bbox, box) for box in known_boxes)):
            break
        parts.append(line.text)
        boxes.append(line.bbox)
        previous_bottom = bottom
    text = '\n'.join(parts)
    if boxes and len(text) <= 1000 and any(char.isalpha() for char in text):
        return text, covering_box(boxes)
    return None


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
            terms_heading = TERMS_HEADING.fullmatch(line.text)
            if terms_heading and not _in_table(line.bbox, table_ranges[page]):
                terms = _terms_value(terms_heading, line, words, table_ranges[page], saved_sources[page])
                if terms:
                    value, box = terms
                    discovered.append({'id': f'printed-{page}-{index}', 'label': 'terms_and_conditions',
                                       'printedLabel': line.text[:terms_heading.end('label')], 'value': value,
                                       'source': {'pageIndex': page, 'bbox': list(box)}})
                    saved_sources[page].append(box)
                continue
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
