"""Identify date-time entries below an invoice total using cached OCR only."""
import re

DATE = 'line_item_date'
DAY = re.compile(r'\d{1,2}[-/]\d{1,2}[-/](?:\d{2}|\d{4})')
CLOCK = re.compile(r'(?:[01]?\d|2[0-3]):[0-5]\d:[0-5]\d(?:[AP]M)?', re.I)
MONEY = re.compile(r'[-+$£€(]*[\d,.]+[.,]\d\d\)?')
MIN_ENTRIES = 3
TOTAL_Y_TOLERANCE = .006
PRICE_Y_TOLERANCE = .008
BOX_Y_TOLERANCE = .004


def _mid_y(word):
    top, bottom = word['geometry']
    return (top[1] + bottom[1]) / 2


def _followed_by_time(day, times):
    (left, top), (right, bottom) = day['geometry']
    return any(0 <= t['geometry'][0][0] - right < 2 * (right - left)
               and abs(_mid_y(t) - _mid_y(day)) < (bottom - top) / 2 for t in times)


def schedule_markers(page):
    """Return date centers and diagnostics. Never use document IDs, labels or table grids."""
    words = [w for b in page['blocks'] for line in b['lines'] for w in line['words']]
    times = [w for w in words if CLOCK.fullmatch(w['value'].strip())]
    if not times:
        return [], 'no_times'
    invoices = [w for w in words if w['value'].strip().casefold() == 'invoice']
    totals = [_mid_y(w) for w in words if w['value'].strip().casefold().strip(':.$') == 'total'
              and any(x['geometry'][1][0] <= w['geometry'][0][0]
                      and abs(_mid_y(x) - _mid_y(w)) < TOTAL_Y_TOLERANCE for x in invoices)]
    if not totals:
        return [], 'no_total'
    cutoff = min(totals)
    centers = set()
    for word in words:
        if DAY.fullmatch(word['value'].strip()) and _mid_y(word) > cutoff and _followed_by_time(word, times):
            left, right = word['geometry']
            centers.add(((left[0] + right[0]) / 2, _mid_y(word)))
    if len(centers) < MIN_ENTRIES:
        return [], 'too_few_entries'
    # Protect the entire page if even one timestamp line looks like a priced billing row.
    if any(MONEY.fullmatch(w['value'].strip()) and
           any(abs(_mid_y(w) - y) < PRICE_Y_TOLERANCE for _, y in centers) for w in words):
        return sorted(centers), 'protected_by_price'
    return sorted(centers), 'schedule'


def covers_marker(field, centers):
    left, top, right, bottom = field['bbox']
    return any(left <= x <= right and top - BOX_Y_TOLERANCE <= y <= bottom + BOX_Y_TOLERANCE
               for x, y in centers)


def filter_dates(predictions, markers):
    """Preserve order, row IDs and untouched records. Markers are indexed by zero-based page."""
    kept, removed = [], []
    for index, field in enumerate(predictions):
        if field['fieldtype'] == DATE and not field.get('use_only_for_ap'):
            centers, status = markers[field['page']]
            if status == 'schedule' and covers_marker(field, centers):
                removed.append(index)
                continue
        kept.append(field)
    return kept, removed
