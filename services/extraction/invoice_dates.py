"""Recover and resolve source-linked invoice dates for the app."""
from dataclasses import dataclass
from datetime import date, datetime
import re

from research.baseline.header_rules import DATE, Line
from research.baseline.line_item_rules import visual_rows
from research.data.shared_ocr import Box, SharedOCR

from .labeled_fields import is_label_start


DATE_LABEL = re.compile(
    r'\b(?P<label>(?P<due>payment\s+due\s+date|due\s+date|date\s+due|due\s+on|pay\s+by|due(?=\s*[:：]))'
    r'|(?P<issue>invoice\s+date|date\s+of\s+invoice|date\s+of\s+issue|issue\s+date|date\s+issued'
    r'|credit(?:\s+(?:note|memo))?\s+date)|date)(?:\s*(?P<separator>[:：])\s*|\s+)'
    rf'(?P<value>{DATE})(?!\d|[/.-]\d)', re.I,
)
NUMERIC_DATE = re.compile(r'^(\d{1,4})\s*([./-])\s*(\d{1,2})\s*\2\s*(\d{2,4})$')
US_POSTAL = re.compile(
    r'\b(?:AL|AK|AZ|AR|CA|CO|CT|DE|DC|FL|GA|HI|ID|IL|IN|IA|KS|KY|LA|ME|MD|MA|MI|MN|MS|MO|MT|NE|NV|'
    r'NH|NJ|NM|NY|NC|ND|OH|OK|OR|PA|RI|SC|SD|TN|TX|UT|VT|VA|WA|WV|WI|WY)\s+\d{5}(?:-\d{4})?\b',
)
US_COUNTRY = re.compile(r'\b(?:United States(?: of America)?|USA)\b', re.I)
OTHER_COUNTRY = re.compile(r'\b(?:Canada|United Kingdom|South Africa|Namibia|Germany|Australia|New Zealand)\b', re.I)


@dataclass(frozen=True)
class DateField:
    label: str
    caption: str
    value: str
    page: int
    box: Box
    priority: int


def _calendar(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _date_options(value: str) -> dict[str, date]:
    numeric = NUMERIC_DATE.fullmatch(value)
    if numeric:
        first, _, middle, last = numeric.groups()
        if len(first) == 4 and len(last) == 2:
            parsed = _calendar(int(first), int(middle), int(last))
            return {'iso': parsed} if parsed else {}
        if len(first) > 2 or len(last) != 4:
            return {}
        y, a, b = int(last), int(first), int(middle)
        return {order: parsed for order, parsed in (('mdy', _calendar(y, a, b)), ('dmy', _calendar(y, b, a))) if parsed}

    # The full match and strict formats prevent adjacent addresses or references from becoming dates.
    normal = re.sub(r'(?<=\d)(?:st|nd|rd|th)\b', '', value, flags=re.I)
    normal = re.sub(r'\bsept\b', 'sep', normal, flags=re.I)
    normal = ' '.join(re.sub(r'[.,-]+', ' ', normal).split())
    for pattern in ('%d %B %Y', '%d %b %Y', '%B %d %Y', '%b %d %Y'):
        try:
            return {'written': datetime.strptime(normal, pattern).date()}
        except ValueError:
            pass
    return {}


def _date_order(options: list[dict[str, date]], header_text: list[str]) -> str | None:
    orders = {next(iter(option)) for option in options if len(option) == 1} & {'mdy', 'dmy'}
    if len(orders) == 1:
        return orders.pop()
    if not orders and not any(OTHER_COUNTRY.search(line) for line in header_text):
        if any(US_POSTAL.search(line) or US_COUNTRY.search(line) for line in header_text):
            return 'mdy'
    return None


def _set_iso_dates(dates: dict[str, dict], header_text: list[str]) -> None:
    options = {label: _date_options(field['value']) for label, field in dates.items()}
    order = _date_order(list(options.values()), header_text)
    for label, field in dates.items():
        values = options[label]
        parsed = values.get(order) if order else None
        if len(set(values.values())) == 1:
            parsed = next(iter(values.values()))
        if parsed:
            field['isoDate'] = parsed.isoformat()


def normalize_extracted_dates(ocr: SharedOCR, headers: list[dict]) -> list[dict]:
    dates = {field['label']: dict(field) for field in headers if field['label'] in ('date_issue', 'date_due')}
    if not dates:
        return headers
    lines = [Line.from_words(row) for row in visual_rows(ocr.pages[0])]
    _set_iso_dates(dates, [line.text for line in lines if line.bbox[1] <= .40])
    return [dates.get(field['label'], field) for field in headers]


def recover_invoice_dates(ocr: SharedOCR, headers: list[dict]) -> list[dict]:
    candidates: dict[str, list[DateField]] = {'date_issue': [], 'date_due': []}
    header_text = []
    for page, words in enumerate(ocr.pages):
        for row in visual_rows(words):
            line = Line.from_words(row)
            if line.bbox[1] > .40:
                continue
            if page == 0:
                header_text.append(line.text)
            for match in DATE_LABEL.finditer(line.text):
                if not is_label_start(line, match.start()) or not _date_options(match['value']):
                    continue
                label = 'date_due' if match['due'] else 'date_issue'
                caption = match['label'] + (match['separator'] or '')
                candidates[label].append(DateField(label, caption, match['value'], page,
                                                   line.box_for(*match.span('value')),
                                                   2 if match['due'] or match['issue'] else 1))

    selected = {}
    for label, found in candidates.items():
        if not found:
            continue
        ranked = sorted(found, key=lambda item: (item.page, -item.priority, item.box[1], item.box[0]))
        best = ranked[0]
        same_rank = [item for item in ranked if (item.page, item.priority) == (best.page, best.priority)]
        if len({item.value for item in same_rank}) == 1:
            selected[label] = best

    dates = {field['label']: dict(field) for field in headers if field['label'] in candidates}
    for label, candidate in selected.items():
        dates[label] = {
            'id': dates.get(label, {}).get('id', f'header-{label}'),
            'label': label, 'value': candidate.value, 'printedLabel': candidate.caption,
            'source': {'pageIndex': candidate.page, 'bbox': list(candidate.box)},
        }

    _set_iso_dates(dates, header_text)
    updated = [dates.get(field['label'], field) for field in headers]
    existing = {field['label'] for field in headers}
    return [*updated, *(field for label, field in dates.items() if label not in existing)]
