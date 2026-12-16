"""Trace expected line-item amounts through app OCR, model rows and export."""
from collections import Counter
from decimal import Decimal

from research.baseline.line_item_rules import visual_rows
from research.data.invoice_labels import AMOUNT


def _cents(amount, credit_note):
    cents = round(Decimal(str(amount)) * 100)
    return abs(cents) if credit_note else cents


def _ocr_amounts(ocr, parse_money, credit_note):
    values = set()
    for page in ocr.pages:
        for row in visual_rows(page):
            for start, word in enumerate(row):
                # Look at a few neighboring OCR words for amounts split by a symbol or thousands separator.
                parts = [word.text]
                for end in range(start, min(start + 5, len(row))):
                    if end > start:
                        if row[end].bbox[0] - row[end - 1].bbox[2] > .018:
                            break
                        parts.append(row[end].text)
                    if (value := parse_money(' '.join(parts))) is not None:
                        values.add(_cents(value, credit_note))
    return values


def amount_audit(expected, ocr, raw, exported, parse_money):
    credit_note = expected['document_type'] == 'credit_note'
    ocr_values = _ocr_amounts(ocr, parse_money, credit_note)
    amount_rows = [[parse_money(field['text']) for field in row['fields'] if field['fieldtype'] == AMOUNT]
                   for row in raw['predictions']['line_items']]
    model_amounts = [value for row in amount_rows for value in row]
    conflicting_rows = [tuple(value for value in row if value is not None) for row in amount_rows
                        if len({value for value in row if value is not None}) > 1]
    conflicting_values = {_cents(value, credit_note) for row in conflicting_rows for value in row}
    model_values = {_cents(value, credit_note) for value in model_amounts if value is not None}
    export_values = {_cents(row['amount'], credit_note) for row in exported['line_items'] if row['amount'] is not None}
    stages = Counter()
    missing_amounts_in_conflicting_rows = 0
    for row in expected['lines']:
        expected_values = {_cents(value, credit_note) for value in [row['amount'], *row.get('alt_amounts', [])]}
        if expected_values & export_values:
            stages['amount_exported'] += 1
        elif expected_values & model_values:
            stages['model_amount_missing_from_export'] += 1
            missing_amounts_in_conflicting_rows += bool(expected_values & conflicting_values)
        elif expected_values & ocr_values:
            stages['ocr_amount_without_matching_model_amount'] += 1
        else:
            stages['amount_not_seen_in_ocr'] += 1
    return {
        'expected_rows': len(expected['lines']),
        'stages': dict(stages),
        'model_amount_fields': len(model_amounts),
        'rows_with_conflicting_model_amounts': len(conflicting_rows),
        'missing_amounts_in_conflicting_rows': missing_amounts_in_conflicting_rows,
        'unparseable_model_amount_fields': sum(value is None for value in model_amounts),
    }
