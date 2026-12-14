"""Benchmark-only disambiguation of model amounts using printed table columns."""
from bisect import bisect_right
import re

from research.baseline.header_rules import CURRENCY_CODE
from research.baseline.line_item_rules import FOOTER, TABLE_GAP, find_table, visual_rows
from research.data.invoice_labels import AMOUNT, PRICE


def _table_rows(words):
    table = None
    previous_bottom = 0
    for row in visual_rows(words):
        top = min(word.bbox[1] for word in row)
        bottom = max(word.bbox[3] for word in row)
        text = ' '.join(word.text for word in row)
        heading = find_table(row)
        if heading is not None:
            labels = heading.labels
            # An invoice with several monetary columns needs stronger currency evidence.
            table = (heading if labels[-1] == AMOUNT and PRICE in labels[:-1]
                     and not re.search(CURRENCY_CODE, text) else None)
        elif table and (FOOTER.match(text) or top - previous_bottom > TABLE_GAP):
            table = None
        elif table:
            yield top, bottom, table
        previous_bottom = bottom


def _columns(fields, table):
    roles = []
    for field in fields:
        left, _, right, _ = field['source']['bbox']
        first = bisect_right(table.boundaries, left)
        if first != bisect_right(table.boundaries, right):
            return ()
        roles.append(table.labels[first])
    return roles


def resolve_model_amount_columns(record, ocr):
    """Drop price-column spans mislabeled as totals when one total is supported."""
    pages = [list(_table_rows(words)) for words in ocr.pages]
    updated = []
    resolved = 0
    for row in record['lineItems']:
        fields = row['fields']
        amounts = [field for field in fields if field['label'] == AMOUNT]
        if len(amounts) < 2 or len({field['source']['pageIndex'] for field in amounts}) != 1:
            updated.append(row)
            continue

        page = amounts[0]['source']['pageIndex']
        centers = [(field['source']['bbox'][1] + field['source']['bbox'][3]) / 2 for field in amounts]
        matching = [table for top, bottom, table in pages[page] if top <= min(centers) <= max(centers) <= bottom]
        if len(matching) == 1:
            roles = _columns(amounts, matching[0])
            if set(roles) == {PRICE, AMOUNT} and roles.count(AMOUNT) == 1:
                discarded = {field['id'] for field, role in zip(amounts, roles, strict=True) if role == PRICE}
                updated.append({**row, 'fields': [field for field in fields if field['id'] not in discarded]})
                resolved += 1
                continue
        updated.append(row)
    return {**record, 'lineItems': updated}, resolved
