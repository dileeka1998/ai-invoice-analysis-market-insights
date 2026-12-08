"""Keyword and position rules for DocILE invoice headers on shared cached OCR."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from itertools import groupby
import re

from research.data.shared_ocr import SharedOCR, Word

Box = tuple[float, float, float, float]
HEADER_LABELS = (
    'document_id', 'vendor_name', 'date_issue', 'amount_total_gross', 'amount_due',
    'currency_code_amount_due',
)
CURRENCY_CODE = r'(?<![A-Z])(?:AED|AUD|BRL|CAD|CHF|CNY|CZK|DKK|EUR|GBP|HKD|HUF|INR|JPY|LKR|MXN|NOK|NZD|PLN|SEK|SGD|USD|ZAR)(?![A-Z])'
CURRENCY_MARK = rf'(?:{CURRENCY_CODE}|[$€£¥₹])'
MONTH = r'(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)'
DATE = (
    rf'(?:\d{{1,4}}\s*[-/.]\s*\d{{1,2}}\s*[-/.]\s*\d{{2,4}}|'
    rf'\d{{1,2}}(?:st|nd|rd|th)?[ .-]+{MONTH}[ ,.-]+\d{{2,4}}|'
    rf'{MONTH}[ .-]+\d{{1,2}}(?:st|nd|rd|th)?[ ,.-]+\d{{2,4}})(?!\w)'
)
AMOUNT = r'(?:\d{1,3}(?:[ ,.]\d{3})+|\d+)(?:[.,]\d{2})?'
PREFIX = r'\s*[:#=]?\s*'
AMOUNT_VALUE = re.compile(
    PREFIX + rf'(?:(?P<prefix>{CURRENCY_MARK})\s*)?'
    rf'(?P<value>[-−]?\s*{AMOUNT}|\(\s*{AMOUNT}\s*\))(?![\d.,/])'
    rf'(?:\s*(?P<suffix>{CURRENCY_MARK}))?(?!\w)',
    re.I,
)
VALUE_PATTERNS = {
    'document_id': re.compile(PREFIX + r'(?P<value>(?:[A-Z]{2,12}\s*[-/]\s*)?[A-Z0-9][A-Z0-9._/-]*[A-Z0-9]|[0-9])(?![\w./-])', re.I),
    'vendor_name': re.compile(PREFIX + r'(?P<value>\S.*)$'),
    'date_issue': re.compile(PREFIX + rf'(?P<value>{DATE})', re.I),
    'amount_total_gross': AMOUNT_VALUE,
    'amount_due': AMOUNT_VALUE,
    'currency_code_amount_due': re.compile(PREFIX + rf'(?P<value>{CURRENCY_MARK})(?!\w)', re.I),
}
LABEL_PATTERNS = {
    'document_id': r'\b(?:tax\s+)?invoice\s*(?:number\b|no\b\.?|id\b|#|n[º°]|ref(?:erence)?\b)|\binv\.?\s*(?:no\b\.?|#)',
    'vendor_name': r'\b(?:supplier\s+name|vendor\s+name|sold\s+by|issued\s+by|supplier(?=\s*:)|vendor(?=\s*:)|from(?=\s*:))',
    'date_issue': r'\b(?:invoice\s+date|date\s+of\s+issue|issue\s+date|date\s+issued)\b',
    'amount_total_gross': r'\b(?:grand\s+total|gross\s+total|total\s+gross|invoice\s+total|total\s+invoice\s+amount|total\s+(?:incl\.?|including)\s+(?:tax|vat|gst))\b',
    'amount_due': r'\b(?:total\s+(?:amount\s+)?due|amount\s+(?:due|payable|outstanding)|balance\s+(?:due|payable|outstanding)|outstanding\s+(?:amount|balance)|total\s+payable|total\s+to\s+pay)\b',
    'currency_code_amount_due': r'\b(?:(?:invoice|billing)\s+currency|currency(?:\s+code)?)\b',
}
LABELS = {kind: re.compile(pattern, re.I) for kind, pattern in LABEL_PATTERNS.items()}
COMPANY = re.compile(r'\b(?:ltd|limited|inc|llc|llp|plc|corp|corporation|gmbh|pty|pvt|company)\b', re.I)
NON_VENDOR = re.compile(r'^(?:tax\s+invoice|invoice\b|supplier\b|vendor\b|customer\b|billing\b|ship\b|bill\b|address\b|VAT\b|page\b)', re.I)
GENERIC_TOTAL = re.compile(
    r'^total(?:\s+amount)?\b(?!\s+(?:due|amount|tax|vat|gst|net|paid|payments?|discount|savings)\b)',
    re.I,
)
GENERIC_DATE = re.compile(r'^date\b', re.I)


def covering_box(boxes: list[Box]) -> Box:
    left, top, right, bottom = zip(*boxes)
    return min(left), min(top), max(right), max(bottom)


@dataclass(frozen=True)
class Line:
    text: str
    word_offsets: tuple[tuple[int, int, Box], ...]
    bbox: Box

    @classmethod
    def from_words(cls, words: list[Word]) -> Line:
        fragments, offsets = [], []
        position = 0
        for word in sorted(words, key=lambda item: item.bbox[0]):
            fragment = word.text.strip()
            fragments.append(fragment)
            offsets.append((position, position + len(fragment), word.bbox))
            position += len(fragment) + 1
        return cls(' '.join(fragments), tuple(offsets), covering_box([word.bbox for word in words]))

    def box_for(self, start: int, end: int) -> Box:
        return covering_box([box for left, right, box in self.word_offsets if left < end and right > start])


@dataclass(frozen=True)
class Candidate:
    text: str
    bbox: Box
    page_index: int
    rank: float
    currency: tuple[str, Box] | None = None


def read_value(kind, line, start, page_index, rank) -> Candidate | None:
    match = VALUE_PATTERNS[kind].match(line.text, start)
    if not match:
        return None
    text = match['value'].strip()
    if kind == 'document_id' and (not any(char.isdigit() for char in text) or re.fullmatch(DATE, text, re.I)):
        return None
    if kind == 'vendor_name' and (
        len(text) > 80 or sum(char.isalpha() for char in text) < 3 or NON_VENDOR.match(text)
    ):
        return None

    currency = None
    if kind == 'amount_due':
        markers = [group for group in ('prefix', 'suffix') if match[group]]
        if len({match[group].casefold() for group in markers}) == 1:
            marker = markers[0]
            currency = match[marker], line.box_for(*match.span(marker))
    return Candidate(text, line.box_for(*match.span('value')), page_index, rank, currency)


def associated_values(kind, label_line, label, lines, page_index, weight):
    start = label.end()
    inline = read_value(kind, label_line, start, page_index, weight)
    if inline is not None:
        yield inline
        return
    if label_line.text[start:].strip(' :=#'):
        return

    left, top, right, bottom = label_line.box_for(*label.span())
    for line in lines:
        x0, y0, _, y1 = line.bbox
        horizontal = x0 - right
        vertical = y0 - bottom
        if -0.005 <= horizontal <= 0.28 and min(bottom, y1) > max(top, y0):
            rank = weight - 0.10 - max(horizontal, 0) * 0.4
        elif 0 <= vertical <= 0.055 and abs(x0 - left) <= 0.055:
            rank = weight - 0.22 - vertical - abs(x0 - left)
        else:
            continue
        value = read_value(kind, line, 0, page_index, rank)
        if value is not None:
            yield value


def extract_headers(ocr: SharedOCR) -> list[dict]:
    candidates = defaultdict(list)
    for page_index, words in enumerate(ocr.pages):
        lines = [Line.from_words(list(line)) for _, line in groupby(words, key=lambda word: word.line_index)]
        for line in lines:
            for kind, pattern in LABELS.items():
                for label in pattern.finditer(line.text):
                    candidates[kind].extend(associated_values(kind, line, label, lines, page_index, 1.0))

            # Standalone "Total" is weaker evidence than an explicitly gross total.
            total = GENERIC_TOTAL.match(line.text)
            if total and line.bbox[1] >= 0.45:
                candidates['amount_total_gross'].extend(
                    associated_values('amount_total_gross', line, total, lines, page_index, 0.64),
                )
            date = GENERIC_DATE.match(line.text)
            if date and line.bbox[1] <= 0.35:
                candidates['date_issue'].extend(
                    associated_values('date_issue', line, date, lines, page_index, 0.64),
                )
            if page_index == 0 and line.bbox[1] <= 0.25 and COMPANY.search(line.text):
                vendor = read_value('vendor_name', line, 0, page_index, 0.55 - line.bbox[1])
                if vendor is not None:
                    candidates['vendor_name'].append(vendor)

    def best(kind):
        is_total = kind in ('amount_total_gross', 'amount_due')
        return min(
            candidates[kind],
            key=lambda value: (-value.rank, -value.page_index if is_total else value.page_index,
                               -value.bbox[1] if is_total else value.bbox[1], value.bbox[0]),
            default=None,
        )

    amount_due = best('amount_due')
    if amount_due is not None and amount_due.currency is not None:
        code, box = amount_due.currency
        candidates['currency_code_amount_due'].append(Candidate(code, box, amount_due.page_index, 1.05))

    fields = []
    for kind in HEADER_LABELS:
        value = best(kind)
        if value is not None:
            fields.append({
                'field_id': f'header-{kind}', 'fieldtype': kind, 'text': value.text,
                'source': {'page_index': value.page_index, 'bbox': list(value.bbox)},
                'confidence': {'value': round(value.rank, 6), 'score_type': 'heuristic'},
                'use_only_for_ap': False, 'chunk_ids': [],
            })
    return fields
