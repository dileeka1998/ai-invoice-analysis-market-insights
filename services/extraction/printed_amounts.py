"""Keep the currency marker attached to an extracted monetary value."""
import re

from research.baseline.header_rules import AMOUNT_VALUE, CURRENCY_MARK
from research.baseline.line_item_rules import visual_rows
from research.data.invoice_labels import AMOUNT, PRICE
from research.data.shared_ocr import SharedOCR, Word, covering_box


MONEY_FIELDS = {'amount_total_gross', 'amount_due', PRICE, AMOUNT}
MARKER = re.compile(CURRENCY_MARK, re.I)


def _gap(left: Word, right: Word) -> float:
    return max(0.0, right.bbox[0] - left.bbox[2])


def _adjacent_marker(row: list[Word], value_index: int, direction: int) -> Word | None:
    marker_index = value_index + direction
    if not 0 <= marker_index < len(row):
        return None
    value, marker = row[value_index], row[marker_index]
    if not MARKER.fullmatch(marker.text):
        return None
    distance = _gap(marker, value) if direction == -1 else _gap(value, marker)
    max_gap = min(.025, value.bbox[3] - value.bbox[1])
    if distance > max_gap:
        return None
    # An isolated symbol between equally close amounts has no clear attachment.
    opposite = marker_index + direction
    if 0 <= opposite < len(row) and AMOUNT_VALUE.fullmatch(row[opposite].text):
        other = row[opposite]
        if (_gap(other, marker) if direction == -1 else _gap(marker, other)) <= distance:
            return None
    return marker


def _printed_amount(field: dict, rows: list[list[Word]]) -> str | None:
    left, top, right, bottom = box = tuple(field['source']['bbox'])
    for row in rows:
        indices = [index for index, word in enumerate(row)
                   if left <= word.bbox[0] and word.bbox[2] <= right
                   and top <= word.bbox[1] and word.bbox[3] <= bottom]
        if not indices:
            continue
        first, last = indices[0], indices[-1]
        words = row[first:last + 1]
        if covering_box([word.bbox for word in words]) != box:
            continue
        text = ' '.join(word.text for word in words)
        match = AMOUNT_VALUE.fullmatch(text)
        if match is None or match['value'].strip() != field['text']:
            continue
        if match['prefix'] or match['suffix']:
            return text
        prefix = _adjacent_marker(row, first, -1)
        suffix = _adjacent_marker(row, last, 1)
        if bool(prefix) != bool(suffix):
            return f'{prefix.text} {text}' if prefix else f'{text} {suffix.text}'
    return None


def printed_amounts(predictions: dict, ocr: SharedOCR) -> dict[str, str]:
    fields = [*predictions['header_fields'], *(field for row in predictions['line_items'] for field in row['fields'])]
    amounts = {}
    rows_by_page = {}
    for field in fields:
        if field['fieldtype'] not in MONEY_FIELDS:
            continue
        page = field['source']['page_index']
        if page not in rows_by_page:
            rows_by_page[page] = visual_rows(ocr.pages[page])
        if printed := _printed_amount(field, rows_by_page[page]):
            amounts[field['field_id']] = printed
    return amounts
