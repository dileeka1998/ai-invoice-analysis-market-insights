"""Read wrapped invoice rows using printed item numbers as row boundaries."""
from contextlib import closing
from dataclasses import dataclass
from decimal import Decimal
from io import BytesIO
from itertools import pairwise
import re
from statistics import median
from subprocess import CalledProcessError
from time import monotonic

from PIL import Image

from research.baseline.header_rules import AMOUNT_VALUE, Line
from research.baseline.line_item_rules import FOOTER, HEADINGS, QUANTITY_VALUE, find_table, visual_rows
from research.data.invoice_labels import AMOUNT, DESCRIPTION, PRICE, QUANTITY
from research.data.shared_ocr import SharedOCR, Word, covering_box

from .ocr import ExtractionDeadline, InvalidDocument, ocr_tsv, page_images, words_from_tsv


REFERENCE = 'line_item_reference'
REFERENCE_HEADER = re.compile(r'(?:#|id|no\.?|item (?:no\.?|#))', re.I)
REFERENCE_VALUE = re.compile(r'\d{1,12}[.)]?')
TABLE_FIELDS = {DESCRIPTION, PRICE, QUANTITY, AMOUNT}


@dataclass(frozen=True)
class Column:
    label: str
    heading: str
    left: float
    right: float


def _columns(row: list[Word]) -> list[Column]:
    groups = []
    for word in row:
        if not groups or word.bbox[0] - groups[-1][-1].bbox[2] > .04:
            groups.append([])
        groups[-1].append(word)

    labels, headings, centers = [], [], []
    for group in groups:
        line = Line.from_words(group)
        heading = line.text
        tokens = tuple(re.findall(r'[a-z0-9]+', heading.casefold()))
        label = REFERENCE if REFERENCE_HEADER.fullmatch(heading) else HEADINGS.get(tokens)
        if not label or label in labels:
            return []
        labels.append(label)
        headings.append(heading)
        centers.append((line.bbox[0] + line.bbox[2]) / 2)
    if not labels or labels[0] != REFERENCE or set(labels[1:]) != TABLE_FIELDS:
        return []
    boundaries = [0.0, *((left + right) / 2 for left, right in pairwise(centers)), 1.0]
    return [Column(label, heading, boundaries[index], boundaries[index + 1])
            for index, (label, heading) in enumerate(zip(labels, headings))]


def _crop_words(image: Image.Image, column: Column, top: float, bottom: float, deadline: float) -> tuple[Word, ...]:
    width, height = image.size
    x0, y0 = int(column.left * width), int(top * height)
    x1, y1 = int(column.right * width), int(bottom * height)
    with image.crop((x0, y0, x1, y1)) as crop:
        buffer = BytesIO()
        crop.save(buffer, format='PNG')
        mode = '11' if column.label == DESCRIPTION else '6'
        words = words_from_tsv(ocr_tsv(buffer.getvalue(), deadline, psm=mode), *crop.size)
    return tuple(Word(word.text, (
        (x0 + word.bbox[0] * (x1 - x0)) / width, (y0 + word.bbox[1] * (y1 - y0)) / height,
        (x0 + word.bbox[2] * (x1 - x0)) / width, (y0 + word.bbox[3] * (y1 - y0)) / height,
    ), word.line_index) for word in words)


def _number(value: str) -> Decimal:
    digits = re.sub(r'[^\d.,]', '', value)
    if len(digits) >= 3 and digits[-3] in ',.':
        digits = re.sub(r'[.,]', '', digits[:-3]) + '.' + digits[-2:]
    else:
        digits = re.sub(r'[.,]', '', digits)
    return Decimal(digits) * (-1 if value.startswith(('-', '−', '(')) else 1)


def _field(row_id: int, column: Column, words: list[Word]) -> dict | None:
    if not words:
        return None
    if column.label == DESCRIPTION:
        text = ' '.join(Line.from_words(row).text for row in visual_rows(tuple(words)))
        if not any(character.isalpha() for character in text):
            return None
    else:
        text = Line.from_words(words).text

    source_box = covering_box([word.bbox for word in words])
    field = {
        'id': f'table-row-{row_id}-{column.label}', 'label': column.label,
        'printedLabel': column.heading, 'value': text,
        'source': {'pageIndex': 0, 'bbox': list(source_box)},
    }
    if column.label == QUANTITY and not QUANTITY_VALUE.fullmatch(text):
        return None
    if column.label in (PRICE, AMOUNT):
        money = AMOUNT_VALUE.fullmatch(text)
        if money is None:
            return None
        field['value'] = money['value'].strip()
        if money['prefix'] or money['suffix']:
            field['printedValue'] = text
    return field


def numbered_table_rows(
    job, ocr: SharedOCR, existing: list[dict], deadline: float, *, reuse_amounts: bool = False,
) -> list[dict] | None:
    if len(ocr.pages) != 1:
        return None

    rows = visual_rows(ocr.pages[0])
    headers = [(index, row) for index, row in enumerate(rows) if find_table(row) is not None]
    if len(headers) != 1:
        return None
    header_index, header = headers[0]
    columns = _columns(header)
    if not columns:
        return None

    anchors, footer_y = [], 1.0
    for row in rows[header_index + 1:]:
        if FOOTER.match(Line.from_words(row).text):
            footer_y = min(word.bbox[1] for word in row)
            break
        markers = [word for word in row if word.bbox[2] < columns[0].right]
        if len(markers) == 1 and REFERENCE_VALUE.fullmatch(markers[0].text):
            anchors.append(markers[0])
    if len(anchors) < max(3, len(existing)) or len({word.text for word in anchors}) != len(anchors):
        return None

    steps = [second.bbox[1] - first.bbox[1] for first, second in pairwise(anchors)]
    stride = median(steps)
    if not .012 <= stride <= .16 or any(step < stride * .45 or step > stride * 2 for step in steps):
        return None
    margin = min(.006, stride * .12)
    starts = [word.bbox[1] - margin for word in anchors]
    bottom = min(footer_y, anchors[-1].bbox[1] + min(.13, stride * .85))
    if any(not starts[0] <= field['source']['bbox'][1] < bottom for row in existing for field in row['fields']):
        return None

    reuse = {PRICE, AMOUNT} if reuse_amounts else set()
    existing_amounts = [field for row in existing for field in row['fields'] if field['label'] in reuse]
    crop_columns = [column for column in columns[1:] if column.label not in reuse]

    try:
        local_deadline = min(deadline - 1, monotonic() + 12)
        with closing(page_images(job.content, job.media_type)) as images:
            png, _, _ = next(images)
        with Image.open(BytesIO(png)) as image:
            crops = [_crop_words(image, column, starts[0], bottom, local_deadline) for column in crop_columns]
    except (ExtractionDeadline, InvalidDocument, CalledProcessError, OSError):
        return None

    result = []
    for index, (start, stop) in enumerate(pairwise([*starts, bottom])):
        row_fields = [_field(index, columns[0], [anchors[index]])]
        for column, words in zip(crop_columns, crops):
            cell = [word for word in words if start <= (word.bbox[1] + word.bbox[3]) / 2 < stop]
            row_fields.append(_field(index, column, cell))
        for label in reuse:
            matching = [field for field in existing_amounts if field['label'] == label and field['source']['pageIndex'] == 0
                        and start <= field['source']['bbox'][1] < stop]
            if len(matching) != 1:
                return None
            row_fields.append(matching[0])
        if any(field is None for field in row_fields):
            return None
        values = {field['label']: field['value'] for field in row_fields}
        quantity = Decimal(values[QUANTITY].replace('−', '-').replace(',', '.').replace(' ', ''))
        if abs(quantity * _number(values[PRICE]) - _number(values[AMOUNT])) > Decimal('0.01'):
            return None
        ordered = {field['label']: field for field in row_fields}
        result.append({'id': index, 'fields': [ordered[column.label] for column in columns]})
    return result
