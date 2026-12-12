"""Recover missing quantity and gross unit-price cells from cached DocILE OCR."""
import argparse
from collections import Counter, defaultdict
from time import monotonic
from zipfile import ZipFile

from docile.dataset import BBox, Field

from research.baseline.line_item_rules import page_items
from research.data.invoice_labels import AMOUNT, DESCRIPTION, PRICE, QUANTITY
from research.data.prepare_docile_pilot import ROOT, write_json
from research.data.shared_ocr import decode_ocr
from research.evaluation.score_development import normalize_text
from research.model.train_invoice_model import ARCHIVE
from tools.audit_layoutlmv3_lir import STUDY, ocr_evidence, read, saved_tuning_run
from tools.docile_lir_compare import fields
from tools.evaluate_lir_confidence import group_split, score_policies, verify_baseline


BASELINE = 'unfiltered'
MIN_ANCHORS = {'one_anchor': 1, 'two_anchors': 2}
TARGETS = (QUANTITY, PRICE)
ANCHORS = (DESCRIPTION, AMOUNT)


def shares_location(field, cell):
    left, top, right, bottom = cell.bbox
    return (max(left, field.bbox.left) < min(right, field.bbox.right)
            and max(top, field.bbox.top) < min(bottom, field.bbox.bottom))


def anchor_matches(field, cell):
    return (shares_location(field, cell)
            and normalize_text(field.fieldtype, field.text) == normalize_text(field.fieldtype, cell.text))


def proposed_cells(predicted, ocr_pages, targets=TARGETS):
    grouped = defaultdict(list)
    page_targets = defaultdict(list)
    for field in predicted:
        if not field.use_only_for_ap:
            grouped[field.line_item_id].append(field)
            if field.fieldtype in targets:
                page_targets[field.page, field.fieldtype].append(field)

    proposals = defaultdict(list)
    for page_index, words in enumerate(ocr_pages):
        for row in page_items(words):
            if not any(label in row for label in targets):
                continue
            owners = {}
            for row_id, predictions in grouped.items():
                anchors = {field.fieldtype for field in predictions if field.page == page_index
                           and field.fieldtype in ANCHORS and field.fieldtype in row
                           and anchor_matches(field, row[field.fieldtype])}
                if anchors:
                    owners[row_id] = len(anchors)
            if len(owners) != 1:
                continue
            row_id, anchors = next(iter(owners.items()))
            existing = {field.fieldtype for field in grouped[row_id]}
            for label in targets:
                if label not in row or label in existing:
                    continue
                cell = row[label]
                if any(shares_location(field, cell) for field in page_targets[page_index, label]):
                    continue
                reconstructed = Field(BBox(*cell.bbox), page_index, text=cell.text, fieldtype=label,
                                      line_item_id=row_id)
                proposals[row_id, label].append((anchors, reconstructed))
    return [values[0] for values in proposals.values() if len(values) == 1]


def is_exact(pair):
    label = pair.gold.fieldtype
    expected = normalize_text(label, pair.gold.text)
    return bool(expected and normalize_text(label, pair.pred.text) == expected)


def evaluate(window, ids, archive, deadline, *, targets=TARGETS, min_anchors=None, expected_by_document=None):
    min_anchors = MIN_ANCHORS if min_anchors is None else min_anchors
    diagnostics = {policy: {label: Counter() for label in targets} for policy in min_anchors}
    eligible_misses = Counter()
    checked_ids = set()

    def predict(docid, _policies):
        record = read(window / 'extractions' / f'{docid}.json')
        predicted = fields(record, docid)
        ocr = decode_ocr(archive.read(f'ocr/{docid}.json'))
        if ocr.input_sha256 != record['method']['ocr']['input_sha256']:
            raise ValueError('Saved prediction and OCR inputs differ.')
        proposals = proposed_cells(predicted, ocr.pages, targets)
        return {BASELINE: predicted, **{policy: predicted + [field for count, field in proposals if count >= minimum]
                                        for policy, minimum in min_anchors.items()}}

    def observe(docid, matchings):
        baseline = matchings[BASELINE].filter(exclude_only_for_ap=True)
        if expected_by_document is not None:
            counts = {'TP': len(baseline.matches), 'FP': len(baseline.false_positives), 'FN': len(baseline.false_negatives)}
            if counts != expected_by_document.get(docid):
                raise ValueError('A replayed document differs from its saved baseline counts.')
            checked_ids.add(docid)
        ocr = decode_ocr(archive.read(f'ocr/{docid}.json'))
        exact_ocr_misses = {id(field) for field in baseline.false_negatives if field.fieldtype in targets
                            and ocr_evidence(field, ocr.pages[field.page]) == 'ocr_exact_text'}
        originals = {id(field) for field in baseline.predictions}
        for field in baseline.false_negatives:
            if id(field) in exact_ocr_misses:
                eligible_misses[field.fieldtype] += 1
        for policy, by_field in diagnostics.items():
            matching = matchings[policy].filter(exclude_only_for_ap=True)
            for pair in matching.matches:
                if id(pair.pred) not in originals:
                    exact = is_exact(pair)
                    category = 'exact_additions' if exact else 'added_with_wrong_text'
                    by_field[pair.pred.fieldtype][category] += 1
                    if exact and id(pair.gold) in exact_ocr_misses:
                        by_field[pair.pred.fieldtype]['exact_additions_among_ocr_misses'] += 1
            for field in matching.false_positives:
                if id(field) not in originals:
                    by_field[field.fieldtype]['unmatched_additions'] += 1

    scores = score_policies(ids, (BASELINE, *min_anchors), predict, deadline, observe=observe)
    if expected_by_document is not None and checked_ids != expected_by_document.keys():
        raise ValueError('The replay did not reproduce every baseline scoring document.')
    return scores, diagnostics, eligible_misses


def quality(diagnostics):
    exact = sum(data.get('exact_additions', 0) for data in diagnostics.values())
    errors = sum(data.get('unmatched_additions', 0) + data.get('added_with_wrong_text', 0)
                 for data in diagnostics.values())
    return exact, errors


def choose(scores, diagnostics):
    baseline = scores[BASELINE]
    viable = []
    for name, data in diagnostics.items():
        correct, errors = quality(data)
        if (correct > errors and scores[name]['exact_values'] > baseline['exact_values']
                and scores[name]['exact_rows'] >= baseline['exact_rows']):
            viable.append(name)
    return max(viable, key=lambda name: (scores[name]['exact_values'], scores[name]['exact_rows'],
                                        -quality(diagnostics[name])[1]), default=None)


def run(seconds):
    deadline = monotonic() + seconds if seconds else float('inf')
    evidence, score, window, ids = saved_tuning_run()
    with ZipFile(ARCHIVE) as archive:
        selection_ids, held_out_ids = group_split(archive, ids)
        selection, selection_diagnostics, selection_misses = evaluate(window, selection_ids, archive, deadline)
        selected = choose(selection, selection_diagnostics)
        held_out, held_out_diagnostics, held_out_misses = evaluate(window, held_out_ids, archive, deadline)
    verify_baseline(selection[BASELINE], held_out[BASELINE], score['tasks']['LIR'])
    output = STUDY / 'cell-reconstruction-600-tuning.json'
    write_json(output, {'source': evidence, 'selection_ids': selection_ids, 'held_out_ids': held_out_ids,
                        'selection': selection, 'selected': selected, 'held_out': held_out,
                        'selection_diagnostics': selection_diagnostics, 'held_out_diagnostics': held_out_diagnostics,
                        'selection_ocr_misses': selection_misses, 'held_out_ocr_misses': held_out_misses})
    for title, results, diagnostics in (('Selection', selection, selection_diagnostics),
                                        ('Held-out development', held_out, held_out_diagnostics)):
        print(title)
        for name, row in results.items():
            correct, errors = quality(diagnostics.get(name, {}))
            print(f"{name}: {row['f1']:.2%} F1, {row['exact_values']} exact values, {row['exact_rows']} exact rows, "
                  f'{correct} exact additions, {errors} incorrect additions')
    print(f'Selected on development: {selected}')
    print(f'Private reconstruction report: {output.relative_to(ROOT)}')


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
