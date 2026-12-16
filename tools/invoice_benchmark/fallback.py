"""Benchmark-only Paddle fallback for multi-page table gaps."""
from collections import Counter
import re

from research.baseline.line_item_rules import find_table, visual_rows
from research.data.invoice_labels import AMOUNT, DESCRIPTION

from .scoring import _result_value, decimal, text


CONTINUATION = re.compile(r'(?:balance\s+)?(?:brought|carried)\s+forward')


def value(row, label):
    return _result_value(row['fields'], label)


def row_page(row):
    return row['fields'][0]['source']['pageIndex']


def is_balance(row):
    description = text(value(row, DESCRIPTION))
    return bool(description and CONTINUATION.fullmatch(description.rstrip(':'))
                and decimal(value(row, AMOUNT)) is not None)


def target_pages(record, ocr):
    if len(ocr.pages) < 2:
        return set()
    occupied = {row_page(row) for row in record['lineItems']}
    marked = {row_page(row) for row in record['lineItems'] if is_balance(row)}
    return {page for page, words in enumerate(ocr.pages)
            if (page not in occupied or page in marked)
            and any(find_table(row) is not None for row in visual_rows(words))}


def reconcile_page(existing, candidate):
    """Fill an empty page or extend a description corroborated by a unique amount."""
    usable = []
    for row in candidate:
        amount = decimal(value(row, AMOUNT))
        description = text(value(row, DESCRIPTION))
        if description and amount is not None and not is_balance(row):
            usable.append((amount, description, row))
    if not existing:
        identities = {(amount, description) for amount, description, _ in usable}
        if len(identities) < 2:
            return [], 0, 0, 0
        # Identical-looking products might be separate rows, so avoid inserting ambiguous repeats.
        occurrences = Counter((amount, description) for amount, description, _ in usable)
        additions = [row for amount, description, row in usable if occurrences[amount, description] == 1]
        return (additions, 0, len(additions), 0) if len(additions) >= 2 else ([], 0, 0, 0)

    rows = [row for row in existing if not is_balance(row)]
    counts = Counter(decimal(value(row, AMOUNT)) for row in rows)
    proposed_counts = Counter(amount for amount, _, _ in usable)
    extensions = {amount: (description, value(row, DESCRIPTION)) for amount, description, row in usable
                  if counts[amount] == proposed_counts[amount] == 1}
    reconciled = []
    extended = 0
    for row in rows:
        amount = decimal(value(row, AMOUNT))
        original = text(value(row, DESCRIPTION))
        extension, printed = extensions.get(amount, ('', None))
        if original and extension.startswith(original + ' '):
            # New text comes from Paddle. The old Tesseract description box no longer covers it.
            fields = [{k: v for k, v in field.items() if k != 'source'} | {'value': printed}
                      if field['label'] == DESCRIPTION else field for field in row['fields']]
            row = {**row, 'fields': fields}
            extended += 1
        reconciled.append(row)
    return reconciled, len(existing) - len(rows), 0, extended


class Fallback:
    def __init__(self, extract_baseline):
        self.extract_baseline = extract_baseline
        self.candidate = None
        self.diagnostics = {}

    def __call__(self, job):
        record, ocr = self.extract_baseline(job)
        targets = target_pages(record, ocr)
        self.diagnostics = {'target_pages': sorted(page + 1 for page in targets),
                            'removed_balance_rows': 0, 'added_rows': 0, 'extended_descriptions': 0}
        if not targets:
            return record, sum(map(len, ocr.pages))

        from .paddle_candidate import PaddleCandidate

        if self.candidate is None:
            self.candidate = PaddleCandidate()

        by_page = {page: [] for page in range(record['pageCount'])}
        for row in record['lineItems']:
            by_page[row_page(row)].append(row)
        for page, _, candidate, _ in self.candidate.read_pages(job, targets):
            existing = by_page[page]
            rows, removed, added, extended = reconcile_page(existing, candidate)
            self.diagnostics['removed_balance_rows'] += removed
            self.diagnostics['added_rows'] += added
            self.diagnostics['extended_descriptions'] += extended
            by_page[page] = rows
        return {**record, 'lineItems': [row for rows in by_page.values() for row in rows]}, sum(map(len, ocr.pages))
