"""Evaluate repeated OCR column alignment for tables without recognized headers."""
import argparse
from collections import Counter
from dataclasses import dataclass
from itertools import combinations
import json
from time import monotonic
from zipfile import ZipFile

from research.baseline.header_rules import AMOUNT_VALUE, Line
from research.baseline.line_item_rules import FOOTER, find_table, visual_rows
from research.data.invoice_labels import LINE_ITEM_LABELS
from research.data.prepare_docile_pilot import ROOT, write_json
from research.data.shared_ocr import decode_ocr
from research.model.train_invoice_model import ARCHIVE
from tools.audit_layoutlmv3_lir import STUDY, read, saved_tuning_run
from tools.docile_lir_compare import fields
from tools.evaluate_lir_confidence import group_split, score_policies, verify_baseline
from tools.evaluate_lir_table_geometry import detect_table, keep


BASELINE = 'unfiltered'
RECOGNIZED = 'recognized_geometry'
CANDIDATES = (BASELINE, RECOGNIZED, 'alignment_footer', 'alignment_bounds')
EDGE_TOLERANCE = 0.018
MIN_COLUMN_GAP = 0.055
MAX_ROW_GAP = 0.07
LEADING_ROW_MARGIN = 0.035
MIN_ALIGNED_ROWS = 3


@dataclass(frozen=True)
class AlignedTable:
    top: float
    footer: float | None


def numeric_edges(row):
    prose = [word.bbox[2] for word in row if sum(char.isalpha() for char in word.text) >= 2
             and AMOUNT_VALUE.fullmatch(word.text) is None]
    if not prose:
        return ()
    first_text_right = min(prose)
    return sorted(word.bbox[2] for word in row if word.bbox[0] >= first_text_right
                  and AMOUNT_VALUE.fullmatch(word.text))


def aligned_candidates(rows, lines):
    edges = [numeric_edges(row) if not FOOTER.match(line.text) else () for row, line in zip(rows, lines)]
    patterns = {(left, right) for columns in edges for left, right in combinations(columns, 2)
                if right - left >= MIN_COLUMN_GAP}
    candidates = set()
    for left, right in patterns:
        run = []
        for index, (columns, line) in enumerate(zip(edges, lines)):
            if run and (FOOTER.match(line.text) or line.bbox[1] - lines[run[-1]].bbox[3] > MAX_ROW_GAP):
                if len(run) >= MIN_ALIGNED_ROWS:
                    candidates.add(tuple(run))
                run = []
            if (any(abs(edge - left) <= EDGE_TOLERANCE for edge in columns)
                    and any(abs(edge - right) <= EDGE_TOLERANCE for edge in columns)):
                run.append(index)
        if len(run) >= MIN_ALIGNED_ROWS:
            candidates.add(tuple(run))
    return candidates


def detect_aligned_table(words):
    rows = visual_rows(words)
    if any(find_table(row) is not None for row in rows):
        return None
    lines = [Line.from_words(row) for row in rows]
    candidates = aligned_candidates(rows, lines)
    if not candidates:
        return None
    best = max(candidates, key=lambda run: (len(run), -run[0], run[-1]))
    if any(other[-1] < best[0] or other[0] > best[-1] for other in candidates):
        return None
    footer = next((line.bbox[1] for line in lines[best[-1] + 1:] if FOOTER.match(line.text)), None)
    return AlignedTable(max(0.0, lines[best[0]].bbox[1] - LEADING_ROW_MARGIN), footer)


def retain(field, known, inferred, policy):
    if policy == BASELINE:
        return True
    if known is not None:
        return keep(field, known, 'table_bounds_and_numeric_columns')
    if inferred is None or policy == RECOGNIZED:
        return True
    y = (field.bbox.top + field.bbox.bottom) / 2
    return (inferred.footer is None or y < inferred.footer) and (policy != 'alignment_bounds' or y >= inferred.top)


def evaluate(window, ids, archive, deadline):
    coverage = Counter()

    def predict(docid, policies):
        record = read(window / 'extractions' / f'{docid}.json')
        predicted = fields(record, docid)
        ocr = decode_ocr(archive.read(f'ocr/{docid}.json'))
        if ocr.input_sha256 != record['method']['ocr']['input_sha256']:
            raise ValueError('Saved prediction and OCR inputs differ.')
        known = [detect_table(page) for page in ocr.pages]
        inferred = [detect_aligned_table(page) if evidence is None else None
                    for page, evidence in zip(ocr.pages, known, strict=True)]
        additional = {index for index, item in enumerate(inferred) if item is not None}
        annotated_additional = set()
        if additional:
            annotation = json.loads(archive.read(f'annotations/{docid}.json'))
            line_item_pages = {field['page'] for field in annotation['line_item_extractions']
                               if field['fieldtype'] in LINE_ITEM_LABELS}
            annotated_additional = additional & line_item_pages
        coverage.update(
            pages=len(known), recognized_pages=sum(item is not None for item in known),
            additional_pages=len(additional), additional_pages_with_lir_annotations=len(annotated_additional),
            additional_pages_with_footer=sum(item is not None and item.footer is not None for item in inferred),
            later_pages=max(0, len(known) - 1),
            additional_later_pages=len(additional - {0}),
            additional_later_pages_with_lir_annotations=len(annotated_additional - {0}),
            invoices_with_additional_pages=bool(additional),
        )
        return {policy: [field for field in predicted if retain(field, known[field.page], inferred[field.page], policy)]
                for policy in policies}

    return score_policies(ids, CANDIDATES, predict, deadline), coverage


def run(seconds):
    deadline = monotonic() + seconds if seconds else float('inf')
    evidence, score, window, ids = saved_tuning_run()
    with ZipFile(ARCHIVE) as archive:
        selection_ids, held_out_ids = group_split(archive, ids)
        selection, selection_coverage = evaluate(window, selection_ids, archive, deadline)
        baseline = selection[BASELINE]
        viable = [name for name in CANDIDATES[2:] if selection[name]['exact_values'] >= baseline['exact_values']
                  and selection[name]['exact_rows'] >= baseline['exact_rows'] and selection[name]['f1'] > baseline['f1']]
        selected = max(viable, key=lambda name: selection[name]['f1'], default=None)
        held_out, held_out_coverage = evaluate(window, held_out_ids, archive, deadline)
    verify_baseline(selection[BASELINE], held_out[BASELINE], score['tasks']['LIR'])
    output = STUDY / 'column-alignment-600-tuning.json'
    write_json(output, {'source': evidence, 'selection_ids': selection_ids, 'held_out_ids': held_out_ids,
                        'selection': selection, 'selected': selected, 'held_out': held_out,
                        'selection_coverage': selection_coverage, 'held_out_coverage': held_out_coverage})
    for title, results, coverage in (('Selection', selection, selection_coverage),
                                     ('Held-out development', held_out, held_out_coverage)):
        print(title)
        for name, row in results.items():
            print(f"{name}: {row['f1']:.2%} F1, {row['FP']} FP, {row['exact_values']} exact values, {row['exact_rows']} exact rows")
        print(dict(coverage))
    print(f'Selected on development: {selected}')
    print(f'Private alignment report: {output.relative_to(ROOT)}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seconds', type=int, default=240, help='Runtime limit in seconds. Use 0 for no limit.')
    args = parser.parse_args()
    if args.seconds < 0:
        parser.error('--seconds must be nonnegative')
    try:
        run(args.seconds)
    except TimeoutError as error:
        parser.exit(1, f'{error}\n')
