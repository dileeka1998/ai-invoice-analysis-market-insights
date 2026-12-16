"""Try image rotation on inspected invoices where OCR + rules found no line items."""
from argparse import ArgumentParser
from collections import Counter
from io import BytesIO
from pathlib import Path
from subprocess import check_output
from time import monotonic

from PIL import Image

from research.baseline.line_item_rules import find_table, page_items, visual_rows
from research.data.invoice_labels import AMOUNT, DESCRIPTION, LINE_ITEM_LABELS
from research.data.prepare_docile_pilot import write_json
from research.model.train_invoice_model import sha256_file
from services.extraction.ocr import ocr_tsv, page_images, words_from_tsv

from .corpus import MEDIA_TYPES, checked_path, read_json, verified_bytes
from .export_ipp import amount
from .scoring import text


ANGLES = (-2, 2, -4, 4, -6, 6)


def rotated_rows(content, media_type, deadline):
    """Rank OCR retries by description and total pairs under the printed table header."""
    (png, width, height), = page_images(content, media_type)
    with Image.open(BytesIO(png)) as image:
        for angle in ANGLES:
            buffer = BytesIO()
            with image.rotate(angle, resample=Image.Resampling.BICUBIC, fillcolor='white') as rotated:
                rotated.save(buffer, format='PNG')
            words = words_from_tsv(ocr_tsv(buffer.getvalue(), deadline), width, height)
            rows = page_items(words)
            headings = [(row, find_table(row)) for row in visual_rows(words)]
            full_table = any(table and set(LINE_ITEM_LABELS) <= set(table.labels) for _, table in headings)
            pairs = sum(DESCRIPTION in row and AMOUNT in row and amount(row[AMOUNT].text) is not None for row in rows)
            yield pairs, angle, rows, [' '.join(w.text for w in row) for row, table in headings if table], full_table


def best_deskew_trial(trials):
    eligible = (trial for trial in trials if trial[0] >= 2 and trial[4])
    return max(eligible, key=lambda retry: (retry[0], len(retry[2]), -abs(retry[1])), default=None)


def exact_matches(predicted, expected):
    expected_counts = Counter((text(row['description']), round(row['amount'] * 100)) for row in expected)
    predicted_counts = Counter((text(row['description']), round(row['amount'] * 100))
                               for row in predicted if row['amount'] is not None)
    return sum((expected_counts & predicted_counts).values())


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--corpus', type=Path, required=True)
    parser.add_argument('--scored-run', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--doc-id', action='append', required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error('Choose a new output path.')
    manifest_path = args.corpus / 'manifest.json'
    manifest_hash = sha256_file(manifest_path)
    entries = {entry['doc_id']: entry for entry in read_json(manifest_path)['documents']}
    frozen = read_json(args.corpus / 'freeze.json')
    baseline = read_json(args.scored_run / 'ocr-rules-predictions.json')
    revision = check_output(['tesseract', '--version'], text=True).splitlines()[0]
    if (manifest_hash != frozen['manifest_sha256'] or manifest_hash != baseline['manifest_sha256']
            or baseline['pipeline'] != 'ocr-rules' or f'({revision})' not in baseline['system']):
        raise ValueError('Frozen inputs or OCR differ from the scored pilot.')
    documents = {}
    for doc_id in dict.fromkeys(args.doc_id):
        item = entries[doc_id]
        path = checked_path(args.corpus / 'documents', Path(item['file']).name)
        content = verified_bytes(path, item['sha256'])
        before = baseline['documents'][doc_id]['line_items']
        after, angle, attempts = before, None, []
        media_type = MEDIA_TYPES[path.suffix.lower()]
        if not before and media_type != 'application/pdf':
            trials = list(rotated_rows(content, media_type, monotonic() + 60))
            attempts = [{'angle': rotation, 'rows': len(rows), 'description_and_total_rows': count,
                         'headings': headings, 'full_table_heading': full_table}
                        for count, rotation, rows, headings, full_table in trials]
            best = best_deskew_trial(trials)
            if best is not None:
                _, angle, rows, _, _ = best
                after = [
                    {'description': row[DESCRIPTION].text if DESCRIPTION in row else '',
                     'amount': amount(row[AMOUNT].text) if AMOUNT in row else None}
                    for row in rows
                ]
        expected = item['expected']['lines']
        old_matches, new_matches = exact_matches(before, expected), exact_matches(after, expected)
        documents[doc_id] = {
            'correction_degrees': angle, 'expected_rows': len(expected),
            'baseline_exact_matches': old_matches, 'trial_exact_matches': new_matches,
            'baseline_rows': before, 'trial_rows': after, 'attempts': attempts,
        }
        print(f'{doc_id}: rows {len(before)} -> {len(after)}; exact matches {old_matches} -> {new_matches}; '
              f'correction {angle if angle is not None else "skipped"}', flush=True)
    write_json(args.output, {'scope': 'development trial on inspected pilot',
                             'manifest_sha256': manifest_hash, 'ocr_revision': revision,
                             'documents': documents})


if __name__ == '__main__':
    main()
