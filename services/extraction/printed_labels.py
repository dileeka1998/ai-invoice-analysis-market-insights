"""Recover visible labels for the worker's existing rule predictions."""
from collections import defaultdict
from itertools import groupby
import re

from research.baseline.header_rules import (
    GENERIC_DATE, GENERIC_TOTAL, LABELS, Line, associated_values,
)
from research.baseline.line_item_rules import FOOTER, HEADINGS, find_table, visual_rows
from research.data.shared_ocr import SharedOCR, Word


def _header_labels(predictions: list[dict], ocr: SharedOCR) -> dict[str, str]:
    by_page = defaultdict(list)
    for field in predictions:
        by_page[field['source']['page_index']].append(field)

    labels = {}
    for page, fields in by_page.items():
        lines = [Line.from_words(list(words)) for _, words in groupby(ocr.pages[page], key=lambda word: word.line_index)]
        for field in fields:
            kind = field['fieldtype']
            rank = field['confidence']['value']
            candidates = set()
            for line in lines:
                matches = [(label, 1.0) for label in LABELS[kind].finditer(line.text)]
                if kind == 'amount_total_gross' and line.bbox[1] >= 0.45:
                    if total := GENERIC_TOTAL.match(line.text):
                        matches.append((total, 0.64))
                if kind == 'date_issue' and line.bbox[1] <= 0.35:
                    if date := GENERIC_DATE.match(line.text):
                        matches.append((date, 0.64))
                for label, weight in matches:
                    for value in associated_values(kind, line, label, lines, page, weight):
                        if (value.text == field['text'] and list(value.bbox) == field['source']['bbox']
                                and round(value.rank, 6) == rank):
                            delimiter = re.match(r'\s*[:=]', line.text[label.end():])
                            candidates.add(label.group() + (delimiter.group() if delimiter else ''))
            if len(candidates) == 1:
                labels[field['field_id']] = candidates.pop()
    return labels


def _table_labels(words: tuple[Word, ...]) -> list[tuple[float, dict[str, str]]]:
    markers = []
    for row in visual_rows(words):
        line = Line.from_words(row)
        if FOOTER.match(line.text):
            markers.append((line.bbox[1], {}))
            continue
        table = find_table(row)
        if table is None:
            continue
        labels = {}
        for kind, cell in table.split_row(row).items():
            heading = Line.from_words(cell).text
            tokens = tuple(re.findall(r'[a-z0-9]+', heading.casefold()))
            if HEADINGS.get(tokens) == kind:
                labels[kind] = heading
        # A new table resets the previous headings even when its own text is ambiguous.
        markers.append((line.bbox[1], labels))
    return markers


def printed_labels(predictions: dict, ocr: SharedOCR) -> dict[str, str]:
    labels = _header_labels(predictions['header_fields'], ocr)
    pages = [_table_labels(words) for words in ocr.pages] if predictions['line_items'] else []
    for row in predictions['line_items']:
        for field in row['fields']:
            source = field['source']
            prior = next((headings for top, headings in reversed(pages[source['page_index']])
                          if top < source['bbox'][1]), {})
            if heading := prior.get(field['fieldtype']):
                labels[field['field_id']] = heading
    return labels
