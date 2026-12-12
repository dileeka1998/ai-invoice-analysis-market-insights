"""Benchmark PDF text-layer recovery on multi-page documents with empty OCR pages."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from subprocess import check_output
from time import monotonic
from types import SimpleNamespace

import pymupdf

from research.baseline.line_item_rules import page_items
from research.data.invoice_labels import AMOUNT, DESCRIPTION
from research.data.shared_ocr import Word

from .__main__ import _write, baseline_record
from .corpus import MEDIA_TYPES, PLAN, fixtures, verified_bytes
from .fallback import is_balance, row_page
from .scoring import score_headers, score_rows


def native_words(page):
    bounds = page.rect
    words = []
    for x0, y0, x1, y1, value, *_ in page.get_text('words'):
        box = (pymupdf.Rect(x0, y0, x1, y1) * page.rotation_matrix) & bounds
        if not box.is_empty:
            normalized = (box.x0 / bounds.width, box.y0 / bounds.height,
                          box.x1 / bounds.width, box.y1 / bounds.height)
            words.append(Word(value, normalized, len(words)))
    return tuple(words)


def native_rows(page):
    rows = []
    for cells in page_items(native_words(page)):
        if not {DESCRIPTION, AMOUNT} <= cells.keys():
            continue
        row = {'fields': [{'label': label, 'value': cell.text,
                           'source': {'pageIndex': page.number, 'bbox': list(cell.bbox)}}
                          for label, cell in cells.items()]}
        if not is_balance(row):
            rows.append(row)
    return rows if len(rows) >= 2 else []


def recover(record, job):
    if job.media_type != 'application/pdf' or record['pageCount'] < 2:
        return record, {}
    occupied = {row_page(row) for row in record['lineItems']}
    targets = set(range(record['pageCount'])) - occupied
    if not targets:
        return record, {}

    additions = {}
    with pymupdf.open(stream=job.content, filetype='pdf') as document:
        if len(document) != record['pageCount']:
            raise ValueError('The PDF text and OCR paths disagree on page count.')
        for page in sorted(targets):
            if rows := native_rows(document[page]):
                additions[page] = rows
    if not additions:
        return record, {}
    rows = [*record['lineItems'], *(row for page_rows in additions.values() for row in page_rows)]
    rows.sort(key=row_page)
    return {**record, 'lineItems': rows}, {page + 1: len(rows) for page, rows in additions.items()}


def run(cache, output):
    if output.exists():
        raise ValueError('Choose a new output path.')
    started = monotonic()
    runtime = {'tesseract': check_output(['tesseract', '--version'], text=True).splitlines()[0],
               'pymupdf': pymupdf.__version__}
    setup = round(monotonic() - started, 3)
    totals, results = Counter(), []
    for case, source in fixtures(cache, 'holdout', False, None, None):
        doc_id = case['doc_id']
        content = verified_bytes(source, case['sha256'])
        print(f'Processing {doc_id} with native-pdf', flush=True)
        started = monotonic()
        job = SimpleNamespace(id=doc_id, sha256=case['sha256'], content=content,
                              media_type=MEDIA_TYPES[source.suffix.lower()])
        baseline, ocr = baseline_record(job)
        native_started = monotonic()
        record, recovered = recover(baseline, job)
        native_elapsed = round(monotonic() - native_started, 3)
        elapsed = round(monotonic() - started, 3)

        expected = case['expected']
        total_label = case.get('total_label', 'amount_due' if doc_id.startswith('currency-dual-') else 'amount_total_gross')
        metrics = score_headers(expected, record['headerFields'], total_label)
        if 'lines' in expected:
            metrics.update(score_rows(expected['lines'], record['lineItems']))
        totals.update(metrics)
        results.append({'id': doc_id, 'category': case.get('category'), 'sha256': job.sha256,
                        'answers_sha256': sha256(json.dumps(expected, sort_keys=True).encode()).hexdigest(),
                        'seconds': elapsed, 'ocr_results': sum(map(len, ocr.pages)), 'metrics': metrics,
                        'native_pdf': {'recovered_pages': recovered, 'added_seconds': native_elapsed}})
        print(f'{doc_id}: {metrics.get("exact_rows", 0)}/{metrics.get("expected_rows", 0)} exact rows, {elapsed}s',
              flush=True)
    _write(output, {'engine': 'native-pdf', 'runtime': runtime, 'split': 'holdout',
                    'plan_sha256': sha256(PLAN.read_bytes()).hexdigest(), 'setup_seconds': setup,
                    'totals': dict(totals), 'files': results})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    run(args.cache, args.output)
