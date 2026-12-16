"""Recover OCR rows from bilingual quantity, unit-price and extension headings."""
from dataclasses import dataclass
from itertools import pairwise
import re
import unicodedata

from research.baseline.header_rules import Line
from research.baseline.line_item_rules import FOOTER, IGNORED, TABLE_GAP, WRAP_GAP, Cell, Table, read_cells, visual_rows
from research.data.invoice_labels import AMOUNT, DESCRIPTION, LINE_ITEM_LABELS, PRICE, QUANTITY
from research.data.shared_ocr import SharedOCR, Word


ALIASES = {
    'description': DESCRIPTION, 'qte qty': QUANTITY, 'qty qte': QUANTITY,
    'prix price': PRICE, 'price prix': PRICE, 'extension': AMOUNT,
    '#': IGNORED, 'item': IGNORED, 'u m': IGNORED, 'uom': IGNORED,
}


def _heading_key(text: str) -> str:
    if text == '#':
        return text
    normalized = unicodedata.normalize('NFKD', text.casefold())
    return ' '.join(re.findall(r'[a-z0-9]+', ''.join(char for char in normalized if not unicodedata.combining(char))))


@dataclass(frozen=True)
class Heading:
    table: Table
    captions: dict[str, str]


def _recognize(words: list[Word]) -> Heading | None:
    groups: list[list[Word]] = []
    for word in words:
        if not groups or word.bbox[0] - groups[-1][-1].bbox[2] > .018:
            groups.append([])
        groups[-1].append(word)
    columns = [Line.from_words(group) for group in groups]
    labels = tuple(ALIASES.get(_heading_key(column.text)) for column in columns)
    if None in labels or any(labels.count(label) != 1 for label in LINE_ITEM_LABELS):
        return None
    centres = [(column.bbox[0] + column.bbox[2]) / 2 for column in columns]
    boundaries = [(left + right) / 2 for left, right in pairwise(centres)]
    description = labels.index(DESCRIPTION)
    # Reference codes stay beside their left heading. Body descriptions can extend well left of their centre heading.
    if description and labels[description - 1] == IGNORED:
        boundaries[description - 1] = min(boundaries[description - 1], columns[description - 1].bbox[2] + .015)
    captions = {label: column.text for label, column in zip(labels, columns) if label != IGNORED}
    return Heading(Table(labels, tuple(boundaries)), captions)


def _read_items(words: tuple[Word, ...]):
    items = []
    heading = None
    previous_bottom = 0.0
    last: dict[str, Cell] | None = None
    for row in visual_rows(words):
        line = Line.from_words(row)
        top, bottom = line.bbox[1], line.bbox[3]
        if recognized := _recognize(row):
            heading, previous_bottom, last = recognized, bottom, None
            continue
        if heading is None or FOOTER.match(line.text) or top - previous_bottom > TABLE_GAP:
            heading, last = None, None
            continue
        cells = read_cells(heading.table, row)
        if all(label in cells for label in LINE_ITEM_LABELS):
            items.append((heading.captions, cells))
            previous_bottom, last = bottom, cells
        elif (last is not None and DESCRIPTION in cells and top - previous_bottom <= WRAP_GAP
              and len(heading.table.split_row(row).get(DESCRIPTION, [])) == len(row)):
            last[DESCRIPTION].append(cells[DESCRIPTION])
            previous_bottom = bottom
        else:
            heading, last = None, None
    return items


def bilingual_rows(ocr: SharedOCR) -> tuple[list[dict], dict[str, str]]:
    rows, labels = [], {}
    for page, words in enumerate(ocr.pages):
        for captions, cells in _read_items(words):
            row_id = len(rows)
            fields = []
            for label in LINE_ITEM_LABELS:
                field_id = f'bilingual-{row_id}-{label}'
                cell = cells[label]
                labels[field_id] = captions[label]
                fields.append({'field_id': field_id, 'fieldtype': label, 'text': cell.text,
                               'source': {'page_index': page, 'bbox': list(cell.bbox)}, 'use_only_for_ap': False})
            rows.append({'line_item_id': row_id, 'fields': fields})
    return rows, labels
