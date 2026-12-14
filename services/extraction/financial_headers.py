"""Recover printed financial headers from aligned OCR rows."""
from collections import defaultdict
from dataclasses import dataclass
import re

from research.baseline.header_rules import Line
from research.baseline.line_item_rules import visual_rows
from research.data.shared_ocr import Box, SharedOCR


CURRENCY_CODES = r'(?:AUD|CAD|CHF|EUR|GBP|JPY|LKR|NAD|NZD|USD|ZAR|ZMW)'
MARKERS = rf'(?:{CURRENCY_CODES}|(?:US|CA|AU|NZ|HK|N|R)?\$|R|€|£|¥|₹)'
CODE = {
    'US$': 'USD', 'CA$': 'CAD', 'AU$': 'AUD', 'NZ$': 'NZD', 'N$': 'NAD', '€': 'EUR', '£': 'GBP',
}
CURRENCY = re.compile(rf'\b(?P<label>(?:(?:invoice|billing)\s+)?currency(?:\s+code)?\s*[:：]?)\s*'
                      rf'(?P<code>{CURRENCY_CODES})\b', re.I)
MONEY = re.compile(
    rf'(?P<value>\(?\s*[-−+]?\s*(?P<prefix>{MARKERS})?\s*'
    rf'(?:\d{{1,3}}(?:[ .,]\d{{3}})+|\d+)(?:[.,]\d{{2}})?'
    rf'\s*(?P<suffix>{MARKERS})?\s*\)?(?:\s+CR)?)$', re.I,
)
LABELS = (
    ('amount_total_net', 2, r'(?:sub\s*total|total\s+exclusive(?:\s+(?:of\s+)?(?:vat|tax|gst))?|'
                           r'net\s+(?:total|amount))'),
    ('amount_total_tax', 3, r'total\s+(?:tax|vat|gst|hst|pst)'),
    ('amount_total_tax', 2, r'(?:(?:sales|value.added)\s+)?(?:tax|vat|gst|hst|pst)'
                           r'(?:\s*\(?\d+(?:[.,]\d+)?\s*%\)?)?'),
    ('amount_total_gross', 3, r'(?:grand|invoice|gross)\s+total|(?:total(?:\s+amount)?)'
                             r'\s*\(?(?:incl\.?|including|inclusive(?:\s+of)?)\s+(?:vat|tax|gst)\)?'),
    ('amount_total_gross', 1, r'total(?:\s+amount)?'),
)
FINANCIAL = re.compile(
    rf'(?P<label>{"|".join(f"(?P<k{i}>{pattern})" for i, (_, _, pattern) in enumerate(LABELS))})'
    rf'(?:\s*[:：]\s*|\s+){MONEY.pattern}', re.I,
)


@dataclass(frozen=True)
class PrintedField:
    label: str
    caption: str | None
    value: str
    page: int
    box: Box
    priority: int


def _separated(line: Line, start: int) -> bool:
    if start == 0:
        return True
    preceding = next((box for _, end, box in reversed(line.word_offsets) if end <= start), None)
    return preceding is not None and line.box_for(start, start + 1)[0] - preceding[2] >= .045


def _currency(marker: str) -> str | None:
    return marker.upper() if re.fullmatch(CURRENCY_CODES, marker, re.I) else CODE.get(marker.upper())


def _field(candidate: PrintedField) -> dict:
    return {
        'id': f'financial-{candidate.label}',
        'label': candidate.label,
        'value': candidate.value,
        'source': {'pageIndex': candidate.page, 'bbox': list(candidate.box)},
        **({'printedLabel': candidate.caption} if candidate.caption else {}),
    }


def recover_financial_headers(ocr: SharedOCR, headers: list[dict], line_items: list[dict]) -> list[dict]:
    last_item_bottom = defaultdict(float)
    for row in line_items:
        for field in row['fields']:
            source = field['source']
            page, bottom = source['pageIndex'], source['bbox'][3]
            last_item_bottom[page] = max(last_item_bottom[page], bottom)

    existing = {field['label'] for field in headers if field['value'].strip()}
    candidates = defaultdict(list)
    for page, words in enumerate(ocr.pages):
        for row in visual_rows(words):
            line = Line.from_words(row)
            for match in CURRENCY.finditer(line.text):
                if _separated(line, match.start()):
                    candidates['invoice_currency'].append(PrintedField(
                        'invoice_currency', match['label'].strip(), match['code'].upper(), page,
                        line.box_for(*match.span('code')), 2,
                    ))
            # Footer rows can start early on short invoices, but must be below detected items.
            if line.bbox[1] < max(.22, last_item_bottom[page] - .002):
                continue
            match = FINANCIAL.search(line.text)
            if not match or not _separated(line, match.start()):
                continue
            index = next(i for i in range(len(LABELS)) if match[f'k{i}'])
            label, priority, _ = LABELS[index]
            value = match['value'].strip()
            candidates[label].append(PrintedField(label, match['label'].strip(), value, page,
                                                  line.box_for(*match.span('value')), priority))
            for group in ('prefix', 'suffix'):
                if match[group] and (code := _currency(match[group])):
                    candidates['invoice_currency'].append(PrintedField(
                        'invoice_currency', None, code, page, line.box_for(*match.span(group)), 1,
                    ))

    recovered = []
    subtotals = candidates.get('amount_total_net', ())
    for label, values in candidates.items():
        if label in existing:
            continue
        if label == 'amount_total_gross':
            values = [field for field in values if field.priority > 1 or last_item_bottom[field.page]
                      or field.box[1] >= .40 or any(other.page == field.page and 0 <= field.box[1] - other.box[1] < .15
                                                  for other in subtotals)]
            if not values:
                continue
        top_priority = max(field.priority for field in values)
        best = [field for field in values if field.priority == top_priority]
        # Keep ambiguous totals, multiple tax rows and conflicting explicit codes unresolved.
        if len({field.value for field in best}) != 1:
            continue
        candidate = best[0] if label == 'invoice_currency' else best[-1]
        recovered.append(_field(candidate))
    return recovered
