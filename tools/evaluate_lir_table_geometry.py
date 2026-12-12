"""Test OCR table boundaries and numeric columns on saved DocILE LIR predictions."""
import argparse
from bisect import bisect_right
from collections import Counter
from dataclasses import dataclass
import json
from time import monotonic
from zipfile import ZipFile

from research.baseline.header_rules import Line
from research.baseline.line_item_rules import FOOTER, Table, find_table, read_cells, visual_rows
from research.data.invoice_labels import DESCRIPTION
from research.data.prepare_docile_pilot import ROOT, write_json
from research.data.shared_ocr import decode_ocr
from research.model.train_invoice_model import ARCHIVE
from tools.audit_layoutlmv3_lir import STUDY, read, saved_tuning_run
from tools.docile_lir_compare import fields
from tools.evaluate_lir_confidence import group_split, score_policies, verify_baseline


BASELINE = 'unfiltered'
CANDIDATES = (BASELINE, 'footer', 'table_bounds', 'table_bounds_and_numeric_columns')
POSITION_MARGIN = 0.01


@dataclass(frozen=True)
class TableEvidence:
    top: float
    footer: float | None
    columns: Table


def detect_table(words):
    rows = visual_rows(words)
    headers = [(index, table) for index, row in enumerate(rows) if (table := find_table(row)) is not None]
    if len(headers) != 1:
        return None
    index, table = headers[0]
    if DESCRIPTION not in table.labels:
        return None

    supporting_rows = 0
    footer = None
    for row in rows[index + 1:]:
        line = Line.from_words(row)
        if FOOTER.match(line.text):
            footer = line.bbox[1]
            break
        cells = read_cells(table, row)
        if DESCRIPTION in cells and len(cells) >= 2:
            supporting_rows += 1
    if supporting_rows < 2:
        return None
    return TableEvidence(Line.from_words(rows[index]).bbox[3], footer, table)


def keep(field, evidence, policy):
    if evidence is None or policy == BASELINE:
        return True
    y = (field.bbox.top + field.bbox.bottom) / 2
    if evidence.footer is not None and y >= evidence.footer:
        return False
    if policy == 'footer':
        return True
    if y < evidence.top - POSITION_MARGIN:
        return False
    if policy != 'table_bounds_and_numeric_columns' or field.fieldtype == DESCRIPTION:
        return True
    if field.fieldtype not in evidence.columns.labels:
        return True
    boundaries = evidence.columns.boundaries
    left = bisect_right(boundaries, field.bbox.left - POSITION_MARGIN)
    right = bisect_right(boundaries, field.bbox.right + POSITION_MARGIN)
    return field.fieldtype in evidence.columns.labels[left:right + 1]


def evaluate(window, ids, policies, archive, deadline):
    coverage = Counter()

    def predict(docid, candidates):
        record = read(window / 'extractions' / f'{docid}.json')
        predicted = fields(record, docid)
        ocr = decode_ocr(archive.read(f'ocr/{docid}.json'))
        if ocr.input_sha256 != record['method']['ocr']['input_sha256']:
            raise ValueError('Saved prediction and OCR inputs differ.')
        pages = [detect_table(words) for words in ocr.pages]
        detected = [evidence for evidence in pages if evidence is not None]
        coverage.update(invoices_with_table=bool(detected), pages=len(pages),
                        pages_with_table=len(detected), pages_with_footer=sum(item.footer is not None for item in detected))
        return {policy: [field for field in predicted if keep(field, pages[field.page], policy)]
                for policy in candidates}

    return score_policies(ids, policies, predict, deadline), coverage


def run(seconds):
    deadline = monotonic() + seconds if seconds else float('inf')
    evidence, score, window, ids = saved_tuning_run()
    with ZipFile(ARCHIVE) as archive:
        selection_ids, held_out_ids = group_split(archive, ids)
        selection, selection_coverage = evaluate(window, selection_ids, CANDIDATES, archive, deadline)
        baseline = selection[BASELINE]
        viable = [name for name in CANDIDATES[1:] if selection[name]['exact_values'] >= baseline['exact_values']
                  and selection[name]['exact_rows'] >= baseline['exact_rows'] and selection[name]['f1'] > baseline['f1']]
        selected = max(viable, key=lambda name: selection[name]['f1'], default=None)
        held_out, held_out_coverage = evaluate(window, held_out_ids, CANDIDATES, archive, deadline)
    verify_baseline(selection[BASELINE], held_out[BASELINE], score['tasks']['LIR'])
    output = STUDY / 'table-geometry-600-tuning.json'
    report = {'source': evidence, 'selection_ids': selection_ids, 'held_out_ids': held_out_ids,
              'selection': selection, 'selected': selected, 'held_out': held_out,
              'selection_coverage': selection_coverage, 'held_out_coverage': held_out_coverage}
    write_json(output, report)
    for split, metrics in (('Selection', selection), ('Held-out development', held_out)):
        print(split)
        for name, row in metrics.items():
            print(f"{name}: {row['f1']:.2%} F1, {row['FP']} FP, {row['exact_values']} exact values, {row['exact_rows']} exact rows")
    print(f'Selected on development: {selected}')
    print(json.dumps(dict(held_out_coverage)))
    print(f'Private geometry report: {output.relative_to(ROOT)}')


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
