"""Propose reviewable word-level line-amount labels from benchmark answer values."""
import argparse
from bisect import bisect_right
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
from subprocess import check_output
from time import monotonic

from research.baseline.header_rules import CURRENCY_CODE
from research.baseline.line_item_rules import visual_rows
from research.data.invoice_labels import AMOUNT
from research.data.shared_ocr import SharedOCR, covering_box
from services.extraction.ocr import read_upload

from .corpus import MEDIA_TYPES, checked_path, verified_bytes
from .export_ipp import amount
from .model_amount_columns import recognized_amount_rows
from .scoring import text


MONEY = re.compile(
    r'\(?\s*[-−+]?\s*(?:[A-Z]{1,3}\$?|[$£€¥₹])?\s*'
    r'(?:\d{1,3}(?:[., ]\d{3})+|\d+)(?:[.,]\d{2})?'
    r'\s*(?:[A-Z]{3}|[$£€¥₹])?\s*\)?(?:\s+CR)?$', re.I,
)
AMOUNT_PREFIX = re.compile(rf'[-−+($£€¥₹]|{CURRENCY_CODE}|[A-Z]{{1,3}}\$', re.I)


def _tokens(value):
    return re.findall(r'[^\W_]+', text(value) or '')


def _contains_description(prefix, expected):
    wanted = _tokens(expected)
    actual = _tokens(' '.join(word.text for word in prefix))
    return bool(wanted) and any(actual[i:i + len(wanted)] == wanted for i in range(len(actual)))


def _amount_spans(row):
    for start, first in enumerate(row):
        if not any(char.isdigit() for char in first.text) and not AMOUNT_PREFIX.fullmatch(first.text.strip()):
            continue
        parts = []
        for end in range(start, min(start + 5, len(row))):
            word = row[end]
            if end > start and word.bbox[0] - row[end - 1].bbox[2] > .018:
                break
            parts.append(word.text)
            joined = ' '.join(parts)
            if MONEY.fullmatch(joined) and (value := amount(joined)) is not None:
                yield start, end + 1, joined, value


def _same_column(table, box):
    if table is None:
        return False
    first = bisect_right(table.boundaries, box[0])
    last = bisect_right(table.boundaries, box[2])
    return first == last and table.labels[first] == AMOUNT


def _cents(value, credit_note):
    cents = round(value * 100)
    return abs(cents) if credit_note else cents


def draft_amount_labels(ocr: SharedOCR, expected: dict) -> list[dict]:
    credit_note = expected['document_type'] == 'credit_note'
    candidates = defaultdict(list)
    for page_index, page in enumerate(ocr.pages):
        indices = {id(word): index for index, word in enumerate(page)}
        tables = {tuple(id(word) for word in row): table for row, table in recognized_amount_rows(page)}
        for row in visual_rows(page):
            table = tables.get(tuple(id(word) for word in row))
            spans = list(_amount_spans(row))
            for left, right, printed, value in spans:
                words = row[left:right]
                bbox = covering_box([word.bbox for word in words])
                in_column = _same_column(table, bbox)
                if in_column and any(
                    other_left <= left and right <= other_right and (other_left, other_right) != (left, right)
                    and _same_column(table, covering_box([word.bbox for word in row[other_left:other_right]]))
                    for other_left, other_right, _, _ in spans
                ):
                    continue
                word_ids = sorted(indices[id(word)] for word in words)
                candidates[_cents(value, credit_note)].append({
                    'page': page_index, 'bbox': list(bbox), 'word_indices': word_ids,
                    'printed': printed, 'amount_column': in_column, 'prefix': row[:left],
                })

    result = []
    for row_index, row in enumerate(expected['lines']):
        matches = candidates[_cents(row['amount'], credit_note)]
        supported = [entry for entry in matches
                     if entry['amount_column'] and _contains_description(entry['prefix'], row['description'])]
        status = 'needs_review' if matches else 'no_exact_ocr_span'
        annotation = None
        if len(supported) == 1:
            entry = supported[0]
            ids = entry['word_indices']
            if ids == list(range(ids[0], ids[-1] + 1)):
                status = 'draft'
                annotation = {key: entry[key] for key in ('page', 'bbox', 'word_indices', 'printed')}
                annotation['fieldtype'] = AMOUNT
        result.append({
            'line': row_index + 1, 'description': row['description'], 'expected_amount': row['amount'],
            'status': status, 'exact_ocr_spans': len(matches), 'annotation': annotation,
            'review_candidates': [{key: value for key, value in match.items() if key != 'prefix'}
                                  for match in matches] if status != 'draft' else [],
        })
    owners = Counter((label['annotation']['page'], tuple(label['annotation']['word_indices']))
                     for label in result if label['annotation'])
    for label in result:
        annotation = label['annotation']
        if annotation and owners[annotation['page'], tuple(annotation['word_indices'])] > 1:
            label['status'] = 'needs_review'
            label['review_candidates'] = [annotation]
            label['annotation'] = None
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--corpus', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--doc-id', required=True, action='append')
    args = parser.parse_args()
    if args.output.exists():
        parser.error('Choose a new output file.')
    manifest = (args.corpus / 'manifest.json').read_bytes()
    files = {item['doc_id']: item for item in json.loads(manifest)['documents']}
    ids = list(dict.fromkeys(args.doc_id))
    if set(ids) - files.keys():
        parser.error('Every requested document must appear in the manifest.')

    documents = []
    coverage = Counter()
    for doc_id in ids:
        item = files[doc_id]
        if 'line_items' not in item['expected']['scored']:
            parser.error(f'{doc_id} has no scored line items.')
        path = checked_path(args.corpus / 'documents', Path(item['file']).name)
        content = verified_bytes(path, item['sha256'])
        ocr = read_upload(content, MEDIA_TYPES[path.suffix.lower()], monotonic() + 180)
        labels = draft_amount_labels(ocr, item['expected'])
        coverage.update(label['status'] for label in labels)
        documents.append({
            'doc_id': doc_id, 'file': item['file'], 'source_sha256': item['sha256'],
            'family': item.get('base_id') or doc_id, 'ocr_sha256': ocr.input_sha256,
            'ocr_pages': [[{'text': word.text, 'bbox': list(word.bbox), 'line_index': word.line_index}
                           for word in page] for page in ocr.pages],
            'labels': labels,
        })
        print(f"{doc_id}: {sum(label['status'] == 'draft' for label in labels)}/{len(labels)} drafts", flush=True)

    with args.output.open('x', encoding='utf-8') as stream:
        json.dump({'scope': 'development drafts pending human review',
                   'manifest_sha256': sha256(manifest).hexdigest(),
                   'ocr_revision': check_output(['tesseract', '--version'], text=True).splitlines()[0],
                   'coverage': dict(coverage), 'documents': documents}, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
    print('Coverage:', dict(coverage))


if __name__ == '__main__':
    main()
