"""Group shared OCR words into line items under recognised table headings."""
from __future__ import annotations

from bisect import bisect_right
from collections import defaultdict
from dataclasses import dataclass
from itertools import pairwise
import re

from research.baseline.header_rules import AMOUNT_VALUE, Box, Line, covering_box
from research.data.shared_ocr import SharedOCR, Word

DESCRIPTION, QUANTITY, PRICE, AMOUNT = (
    'line_item_description', 'line_item_quantity',
    'line_item_unit_price_gross', 'line_item_amount_gross',
)
LINE_ITEM_LABELS = (DESCRIPTION, QUANTITY, PRICE, AMOUNT)
IGNORED = 'ignored'
# Recognise non-target columns so their content cannot bleed into a target cell.
HEADING_PHRASES = {
    DESCRIPTION: 'item description|product description|service description|work description|description|particulars|details|product|service|item|location',
    QUANTITY: 'quantity|qty|q ty|ordered qty|number of spots|no of spots|spots|hours|units',
    PRICE: 'gross unit price|unit price gross|price per unit|unit price|unit cost|unit rate|spot rate|gross rate|rate|price',
    AMOUNT: 'gross amount|gross total|gross value|line total|line amount|extended amount|extended price|amount|gross|total|charges',
    IGNORED: 'net unit price|unit price net|net rate|net price|unit price excl tax|unit price excl vat|net amount|amount net|net total|total net|amount excl tax|amount excl vat|net|item code|product code|customer code|line no|item no|order number|part number|stock code|code|sku|line|no|start date|end date|air date|date|start time|end time|start|end|time|length|duration|unit of measure|unit|uom|discount|tax rate|tax|vat|gst|currency',
}
HEADINGS = {
    tuple(phrase.split()): label for label, phrases in HEADING_PHRASES.items() for phrase in phrases.split('|')
}
MAX_HEADING_WORDS = max(map(len, HEADINGS))
QUANTITY_VALUE = re.compile(r'[-−]?\s*\d+(?:[.,]\d+)?')
FOOTER = re.compile(
    r'^(?:sub\s*total|invoice\s+total|grand\s+total|total\s+due|total\s+amount|'
    r'amount\s+(?:due|paid|payable)|balance\s+(?:due|payable)|payment\s+terms|'
    r'tax\s+(?:summary|total)|total(?:\s*[:=]?\s*[$€£¥₹]?\s*\d|$))',
    re.I,
)
WRAP_GAP = 0.030
TABLE_GAP = 0.11


def vertical_centre(word: Word) -> float:
    return (word.bbox[1] + word.bbox[3]) / 2


def visual_rows(words: tuple[Word, ...]) -> list[list[Word]]:
    """Join aligned words even when OCR put them into separate column blocks."""
    rows = []
    for word in sorted(words, key=lambda value: (vertical_centre(value), value.bbox[0])):
        if rows:
            anchor = rows[-1][0]
            height = min(word.bbox[3] - word.bbox[1], anchor.bbox[3] - anchor.bbox[1])
            tolerance = max(0.003, min(0.012, height * 0.55))
            if abs(vertical_centre(word) - vertical_centre(anchor)) <= tolerance:
                rows[-1].append(word)
                continue
        rows.append([word])
    return [sorted(row, key=lambda word: word.bbox[0]) for row in rows]


@dataclass(frozen=True)
class Table:
    labels: tuple[str, ...]
    boundaries: tuple[float, ...]

    def split_row(self, words: list[Word]) -> dict[str, list[Word]]:
        cells = defaultdict(list)
        for word in words:
            centre = (word.bbox[0] + word.bbox[2]) / 2
            label = self.labels[bisect_right(self.boundaries, centre)]
            if label != IGNORED:
                cells[label].append(word)
        return cells


def find_table(words: list[Word]) -> Table | None:
    tokens = []
    for word in words:
        tokens.extend((part, word.bbox) for part in re.findall(r'[a-z0-9]+', word.text.casefold()))
    centres, labels = [], []
    selected = {}
    index = 0
    matched_tokens = 0
    while index < len(tokens):
        for size in range(min(MAX_HEADING_WORDS, len(tokens) - index), 0, -1):
            phrase = tokens[index:index + size]
            label = HEADINGS.get(tuple(token for token, _ in phrase))
            if label is None or any(right[0] - left[2] > 0.025 for (_, left), (_, right) in pairwise(phrase)):
                continue
            matched_tokens += size
            index += size
            left, _, right, _ = covering_box([box for _, box in phrase])
            centre = (left + right) / 2
            # A repeated header token inside the same OCR word is one position.
            if not centres or centre - centres[-1] >= 0.02:
                if label != IGNORED:
                    strength = (any(token == 'gross' for token, _ in phrase), size)
                    if label in selected:
                        previous, rank = selected[label]
                        if strength > rank:
                            labels[previous] = IGNORED
                        else:
                            label = IGNORED
                    if label != IGNORED:
                        selected[label] = (len(labels), strength)
                centres.append(centre)
                labels.append(label)
            break
        else:
            index += 1
    numeric_columns = sum(label in selected for label in LINE_ITEM_LABELS[1:])
    has_table_columns = (DESCRIPTION in selected and numeric_columns >= 1) or numeric_columns >= 2
    if not has_table_columns or matched_tokens * 2 < len(tokens) or any(token.isdigit() for token, _ in tokens):
        return None
    boundaries = tuple((left + right) / 2 for left, right in pairwise(centres))
    return Table(tuple(labels), boundaries)


@dataclass
class Cell:
    text: str
    bbox: Box

    def append(self, continuation: Cell) -> None:
        self.text = f'{self.text} {continuation.text}'
        self.bbox = covering_box([self.bbox, continuation.bbox])


def read_cells(table: Table, words: list[Word]) -> dict[str, Cell]:
    fields = {}
    for label, cell_words in table.split_row(words).items():
        line = Line.from_words(cell_words)
        if label == DESCRIPTION:
            if any(character.isalpha() for character in line.text):
                fields[label] = Cell(line.text, line.bbox)
        elif label == QUANTITY:
            if QUANTITY_VALUE.fullmatch(line.text):
                fields[label] = Cell(line.text, line.bbox)
        else:
            amount = AMOUNT_VALUE.fullmatch(line.text)
            if amount is not None:
                fields[label] = Cell(amount['value'].strip(), line.box_for(*amount.span('value')))
    return fields


def page_items(words: tuple[Word, ...]) -> list[dict[str, Cell]]:
    items = []
    table = None
    previous_bottom = 0.0
    open_item = None
    leading_description = None
    for row in visual_rows(words):
        line = Line.from_words(row)
        top, bottom = line.bbox[1], line.bbox[3]
        if FOOTER.match(line.text):
            table = None
            continue
        header = find_table(row)
        if header is not None:
            table, previous_bottom = header, bottom
            open_item, leading_description = None, None
            continue
        if table is None or top - previous_bottom > TABLE_GAP:
            table = None
            continue

        fields = read_cells(table, row)
        description = fields.get(DESCRIPTION)
        has_number = any(label in fields for label in LINE_ITEM_LABELS[1:])
        near_previous = top - previous_bottom <= WRAP_GAP
        if has_number:
            if leading_description is not None and near_previous:
                if description is not None:
                    leading_description.append(description)
                fields[DESCRIPTION] = leading_description
            # An isolated number in one column lacks enough evidence for a row.
            if len(fields) < 2:
                continue
            items.append(fields)
            open_item, leading_description = fields, None
            previous_bottom = bottom
        elif description is not None and near_previous:
            if open_item is not None and DESCRIPTION in open_item:
                open_item[DESCRIPTION].append(description)
            elif leading_description is None:
                leading_description = description
            else:
                leading_description.append(description)
            previous_bottom = bottom
        else:
            open_item, leading_description = None, None
    return items


def extract_line_items(ocr: SharedOCR) -> list[dict]:
    items = []
    for page_index, words in enumerate(ocr.pages):
        for row in page_items(words):
            row_id = len(items)
            fields = []
            for label in LINE_ITEM_LABELS:
                if label not in row:
                    continue
                value = row[label]
                fields.append({
                    'field_id': f'row-{row_id}-{label}', 'fieldtype': label, 'text': value.text,
                    'source': {'page_index': page_index, 'bbox': list(value.bbox)},
                    'confidence': {'value': 0.8, 'score_type': 'heuristic'},
                    'use_only_for_ap': False, 'chunk_ids': [],
                })
            items.append({'line_item_id': row_id, 'fields': fields})
    return items
