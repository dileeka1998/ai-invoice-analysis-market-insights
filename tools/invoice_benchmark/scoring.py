"""Compare invoice outputs using documented exact-match metrics."""
from collections import defaultdict
from datetime import datetime
from decimal import Decimal, InvalidOperation
import re
import unicodedata


HEADER_LABELS = {
    'invoice_number': 'document_id', 'vendor_name': 'vendor_name', 'client_name': 'customer_name',
    'invoice_date': 'date_issue', 'due_date': 'date_due', 'currency': 'currency_code_amount_due',
    'total': 'amount_total_gross',
}
ROW_LABELS = {
    'reference': 'line_item_reference', 'description': 'line_item_description',
    'quantity': 'line_item_quantity', 'unit_price': 'line_item_unit_price_gross',
    'amount': 'line_item_amount_gross',
}
AMOUNT = re.compile(r'^\s*(?:[A-Z]{1,3}\$?|[$£€¥₹])?\s*([()−+\-\d., ]+)\s*(?:[A-Z]{3}|[$£€¥₹])?\s*$', re.I)


def text(value):
    if value is None:
        return None
    return ' '.join(unicodedata.normalize('NFKC', str(value)).casefold().split()) or None


def decimal(value):
    if value is None:
        return None
    if not isinstance(value, str):
        number = Decimal(str(value))
        return number if number.is_finite() else None
    match = AMOUNT.fullmatch(value.replace('\u00a0', ' ').replace('\u202f', ' '))
    if not match or not any(char.isdigit() for char in match[1]):
        return None
    amount = match[1].strip().replace(' ', '').replace('−', '-')
    negative = amount.startswith(('-', '('))
    amount = amount.strip('()+-')
    offset = max(amount.rfind('.'), amount.rfind(','))
    if offset >= 0 and 1 <= len(amount) - offset - 1 <= 2:
        amount = re.sub(r'[.,]', '', amount[:offset]) + '.' + amount[offset + 1:]
    else:
        amount = re.sub(r'[.,]', '', amount)
    try:
        return Decimal(('-' if negative else '') + amount)
    except InvalidOperation:
        return None


def date(value):
    normalized = text(value)
    if not normalized:
        return None
    normal = (normalized.replace('.', '/') if re.fullmatch(r'\d{1,2}\.\d{1,2}\.\d{4}', normalized)
              else re.sub(r'\bsept\b', 'sep', normalized.replace('.', '')))
    formats = ('%Y-%m-%d', '%Y/%m/%d', '%d %b %Y', '%b %d, %Y', '%B %d, %Y', '%m/%d/%Y', '%d/%m/%Y')
    options = set()
    for pattern in formats:
        try:
            options.add(datetime.strptime(normal, pattern).date())
        except ValueError:
            pass
    # Avoid scoring a numeric date by choosing its interpretation using the answer key.
    return options.pop() if len(options) == 1 else None


def _result_value(fields: list[dict], label: str):
    matches = {field['value'] for field in fields if field['label'] == label and field.get('value')}
    return matches.pop() if len(matches) == 1 else None


def score_headers(expected, fields, total_label):
    metrics = defaultdict(int)
    for name, standard in HEADER_LABELS.items():
        if name not in expected or ('scored' in expected and name not in expected['scored']):
            continue
        label = total_label if name == 'total' else standard
        if expected[name] in (None, ''):
            metrics['expected_absent_headers'] += 1
            if any(field['label'] == label and field.get('value') for field in fields):
                metrics['unexpected_headers'] += 1
            continue
        normalize = date if name.endswith('_date') else decimal if name == 'total' else text
        value = _result_value(fields, label)
        metrics['expected_headers'] += 1
        if value is None:
            metrics['missing_headers'] += 1
        elif normalize(expected[name]) is not None and normalize(value) == normalize(expected[name]):
            metrics['correct_headers'] += 1
        else:
            metrics['wrong_headers'] += 1
    return dict(metrics)


def _correct_cells(expected, predicted):
    hits = 0
    for name in ROW_LABELS:
        if name not in expected or expected[name] is None or expected[name] == '':
            continue
        normalize = text if name in ('reference', 'description') else decimal
        expected_values = [expected[name]]
        if name == 'amount':
            expected_values.extend(expected.get('alt_amounts') or [])
        actual = normalize(predicted.get(name))
        hits += int(actual is not None and actual in {normalize(value) for value in expected_values})
    return hits


def _cell_count(row):
    return sum(name in row and row[name] not in (None, '') for name in ROW_LABELS)


def score_rows(expected, rows):
    predicted = [{name: _result_value(row['fields'], label) for name, label in ROW_LABELS.items()} for row in rows]
    # Prefer the strongest exact-cell pair among repeated descriptions.
    candidates = []
    by_description = defaultdict(list)
    for index, row in enumerate(predicted):
        if key := text(row['description']):
            by_description[key].append(index)
    for index, row in enumerate(expected):
        for match in by_description[text(row.get('description'))]:
            candidates.append((-_correct_cells(row, predicted[match]), index, match))
    used_expected, used_predicted = set(), set()
    correct_cells = exact_rows = 0
    for hits, index, match in sorted(candidates):
        if index in used_expected or match in used_predicted:
            continue
        used_expected.add(index)
        used_predicted.add(match)
        correct_cells += -hits
        exact_rows += int(-hits == _cell_count(expected[index]))
    return {
        'expected_rows': len(expected), 'predicted_rows': len(predicted), 'matched_descriptions': len(used_expected),
        'exact_rows': exact_rows, 'missing_rows': len(expected) - len(used_expected),
        'extra_rows': len(predicted) - len(used_predicted),
        'expected_cells': sum(_cell_count(row) for row in expected), 'correct_cells': correct_cells,
    }
