"""Select per-field confidence thresholds and check them on held-out development groups."""
from collections import Counter
from itertools import product
import json
from time import monotonic
from zipfile import ZipFile

from docile.dataset import CachingConfig, Dataset
from docile.evaluation.line_item_matching import get_lir_matches
from docile.evaluation.pcc import get_document_pccs

from research.data.invoice_labels import AMOUNT, DESCRIPTION, LINE_ITEM_LABELS
from research.data.prepare_docile_pilot import ROOT, split_records, write_json
from research.evaluation.score_development import normalize_text
from research.model.train_invoice_model import ARCHIVE
from tools.audit_layoutlmv3_lir import STUDY, read, saved_tuning_run
from tools.docile_lir_compare import fields


BASELINE = (0.0, 0.0)
CANDIDATES = tuple(product((0.0, 0.65, 0.85), repeat=2))


def group_split(archive, ids):
    records = {docid: json.loads(archive.read(f'annotations/{docid}.json')) for docid in ids}
    return split_records(records, fraction=1 / 3)


def document_counts(matching):
    matching = matching.filter(exclude_only_for_ap=True)
    gold_by_row = Counter(field.line_item_id for field in matching.annotations)
    pred_by_row = Counter(field.line_item_id for field in matching.predictions)
    exact_by_row_pair = Counter()
    for pair in matching.matches:
        label = pair.gold.fieldtype
        gold_text = normalize_text(label, pair.gold.text)
        if gold_text and gold_text == normalize_text(label, pair.pred.text):
            exact_by_row_pair[pair.gold.line_item_id, pair.pred.line_item_id] += 1
    rows = {
        'expected_rows': len(gold_by_row), 'predicted_rows': len(pred_by_row),
        'exact_rows': sum(count == gold_by_row[gold] == pred_by_row[pred]
                          for (gold, pred), count in exact_by_row_pair.items()),
    }
    by_field = {}
    for label in LINE_ITEM_LABELS:
        subset = matching.filter(fieldtype=label)
        by_field[label] = {'TP': len(subset.matches), 'FP': len(subset.false_positives),
                           'FN': len(subset.false_negatives)}
    counts = {
        'TP': len(matching.matches), 'FP': len(matching.false_positives), 'FN': len(matching.false_negatives),
        'exact_values': sum(exact_by_row_pair.values()),
        'expected_values': sum(bool(normalize_text(field.fieldtype, field.text)) for field in matching.annotations),
        **rows,
    }
    return counts, by_field


def ratio(numerator, denominator):
    return numerator / denominator if denominator else None


def summarize(counts, by_field, eligible):
    tp, fp, fn = (counts[key] for key in ('TP', 'FP', 'FN'))
    return {**counts, 'eligible_invoices': eligible, 'by_field': by_field,
            'precision': ratio(tp, tp + fp), 'recall': ratio(tp, tp + fn),
            'f1': ratio(2 * tp, 2 * tp + fp + fn),
            'exact_value_coverage': ratio(counts['exact_values'], counts['expected_values']),
            'exact_row_coverage': ratio(counts['exact_rows'], counts['expected_rows'])}


def score_policies(ids, candidates, predict, deadline, observe=None):
    documents = Dataset('lir-postprocessing', ARCHIVE, docids=ids, load_annotations=False,
                        load_ocr=False, cache_images=CachingConfig.OFF)
    totals = {candidate: Counter() for candidate in candidates}
    by_field = {candidate: {label: Counter() for label in LINE_ITEM_LABELS} for candidate in candidates}
    eligible = 0
    for index, document in enumerate(documents, 1):
        if monotonic() >= deadline:
            raise TimeoutError('Stopped at the runtime limit. To run manually, pass --seconds 0.')
        with document:
            gold = [field for field in document.annotation.li_fields if field.fieldtype in LINE_ITEM_LABELS]
            if gold:
                eligible += 1
                predictions = predict(document.docid, candidates)
                pccs = get_document_pccs(document)
                matchings = {}
                for candidate, retained in predictions.items():
                    matching, _ = get_lir_matches(retained, gold, pccs)
                    matchings[candidate] = matching
                    counts, labels = document_counts(matching)
                    totals[candidate].update(counts)
                    for label, label_counts in labels.items():
                        by_field[candidate][label].update(label_counts)
                if observe is not None:
                    observe(document.docid, matchings)
        if index % 50 == 0 or index == len(ids):
            print(f'Scored {index}/{len(ids)} invoices across {len(candidates)} policies.', flush=True)
    return {candidate: summarize(totals[candidate], by_field[candidate], eligible) for candidate in candidates}


def evaluate(window, ids, candidates, deadline):
    def predict(docid, policies):
        predicted = fields(read(window / 'extractions' / f'{docid}.json'), docid)
        result = {}
        for candidate in policies:
            cutoffs = dict(zip((DESCRIPTION, AMOUNT), candidate, strict=True))
            result[candidate] = [field for field in predicted if field.score >= cutoffs.get(field.fieldtype, 0)]
        return result

    return score_policies(ids, candidates, predict, deadline)


def verify_baseline(selection, held_out, expected):
    for label, metrics in expected['by_field'].items():
        actual = selection['by_field'][label] + held_out['by_field'][label]
        if any(actual[key] != metrics[key] for key in ('TP', 'FP', 'FN')):
            raise ValueError(f'Baseline counts differ from the saved score for {label}.')


def report_rows(scores):
    return [{'description_cutoff': description, 'gross_amount_cutoff': amount, **metrics}
            for (description, amount), metrics in scores.items()]


def run(seconds):
    deadline = monotonic() + seconds if seconds else float('inf')
    evidence, score, window, ids = saved_tuning_run()
    with ZipFile(ARCHIVE) as archive:
        selection_ids, held_out_ids = group_split(archive, ids)
    selection = evaluate(window, selection_ids, CANDIDATES, deadline)
    selected = max(CANDIDATES, key=lambda pair: (selection[pair]['f1'], -sum(pair), -pair[0]))
    print(f'Selected description cutoff {selected[0]:.2f} and gross amount cutoff {selected[1]:.2f}.', flush=True)
    held_out = evaluate(window, held_out_ids, tuple(dict.fromkeys((BASELINE, selected))), deadline)

    verify_baseline(selection[BASELINE], held_out[BASELINE], score['tasks']['LIR'])
    output = STUDY / 'confidence-600-tuning.json'
    write_json(output, {'source': evidence, 'selection_ids': selection_ids, 'held_out_ids': held_out_ids,
                        'selection': report_rows(selection), 'selected_cutoffs': selected,
                        'held_out': report_rows(held_out)})
    print(json.dumps(report_rows(held_out), indent=2))
    print(f'Private confidence report: {output.relative_to(ROOT)}')


if __name__ == '__main__':
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seconds', type=int, default=240, help='Runtime limit in seconds. Use 0 for no limit.')
    args = parser.parse_args()
    if args.seconds < 0:
        parser.error('--seconds must be nonnegative')
    try:
        run(args.seconds)
    except TimeoutError as error:
        parser.exit(1, f'{error}\n')
