"""Compare cached organizer predictions on annotated validation. No training or test access."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from research.data.prepare_docile_pilot import ROOT, write_json
from research.model.train_invoice_model import ARCHIVE, sha256_file, verify_archive
from tools.docile_validation_row_study import validation_ids
from tools.download_docile_roberta_predictions import PREDICTIONS

RUNS = ROOT / '.local-runs/docile-organizer-reproduction'
FROZEN = RUNS / 'full-20261215-070724-669'
COMBINED = RUNS / 'schedule-validation-20261215-01'
PLAN = RUNS / 'matched-exposure-20261215-02/plan.json'
OPPOSITE = {f'line_item_{kind}_{a}': f'line_item_{kind}_{b}'
            for kind in ('amount', 'unit_price') for a, b in [('net', 'gross'), ('gross', 'net')]}
BUCKETS = ('both', 'layout_only', 'roberta_only', 'neither')


def read(path):
    return json.loads(path.read_bytes())


def region(field, pcc):
    points = frozenset(pcc.get_covered_pccs(field.bbox, field.page))
    return (field.page, points) if points else None


def transfer_labels(layout, roberta, pcc):
    """Prediction-only trial. Preserve LayoutLMv3 boxes, order, scores and line-item IDs."""
    labels = defaultdict(set)
    for f in roberta:
        if f.fieldtype in OPPOSITE:
            labels[region(f, pcc)].add(f.fieldtype)
    present = {(f.line_item_id, f.fieldtype) for f in layout}
    changes = {}
    for j, f in enumerate(layout):
        other = OPPOSITE.get(f.fieldtype)
        if not other or (f.line_item_id, other) in present:
            continue
        key = region(f, pcc)
        if key and labels.get(key) == {other}:
            changes[j] = other
    counts = Counter((layout[j].line_item_id, t) for j, t in changes.items())
    return [replace(f, fieldtype=changes[j]) if j in changes and counts[f.line_item_id, changes[j]] == 1
            else f for j, f in enumerate(layout)]


def counts(m):
    return [len(m.matches), len(m.false_positives), len(m.false_negatives)]


def f1(tp, fp, fn):
    return (2 * tp) / (2 * tp + fp + fn) if tp + fp + fn else 0.


def document_oracle(pairs):
    """Maximum pooled F1 if gold could select one intact prediction list per document."""
    # At a given ratio r, maximize sum(2 TP - r * (2 TP + FP + FN)) independently.
    numerator, denominator = 0, 1
    while True:
        def value(row):
            tp, fp, fn = row
            return 2 * tp * denominator - numerator * (2 * tp + fp + fn)
        selected = [int(value(b) > value(a)) for a, b in pairs]
        tp, fp, fn = (sum(pair[k][j] for pair, k in zip(pairs, selected, strict=True)) for j in range(3))
        new_denominator = 2 * tp + fp + fn
        if 2 * tp * denominator == numerator * new_denominator:
            return {'f1': f1(tp, fp, fn), 'roberta_documents': sum(selected), 'counts': [tp, fp, fn]}
        numerator, denominator = 2 * tp, new_denominator


def compare_document(gold, layout, roberta, pcc, r_match):
    from docile.evaluation.line_item_matching import get_lir_matches
    # Both scorers use the very same gold objects. Never compare predicted row numbers across models.
    hybrid = transfer_labels(layout, roberta, pcc)
    left = get_lir_matches(layout, gold, pcc)[0]
    trial = left if hybrid == layout else get_lir_matches(hybrid, gold, pcc)[0]
    a, b, c = ({id(pair.gold) for pair in m.matches} for m in (left, r_match, trial))
    by_field = defaultdict(Counter)
    for g in gold:
        bucket = BUCKETS[2 * (id(g) not in a) + (id(g) not in b)]
        by_field[g.fieldtype][bucket] += 1
    missing = defaultdict(list)
    for g in left.false_negatives:
        if g.fieldtype in OPPOSITE:
            missing[region(g, pcc), g.fieldtype].append(g)
    for pred in left.false_positives:
        if pred.fieldtype not in OPPOSITE:
            continue
        key = region(pred, pcc)
        candidates = missing.get((key, OPPOSITE[pred.fieldtype]), [])
        if key and len(candidates) == 1:
            g = candidates.pop()
            by_field[g.fieldtype]['gross_net_misses'] += 1
            if id(g) in b:
                by_field[g.fieldtype]['gross_net_recovered_by_roberta'] += 1

    def extra(m):
        return Counter((f.fieldtype, region(f, pcc) or (f.page, f.bbox.to_tuple())) for f in m.false_positives)

    return {'layout': counts(left), 'roberta': counts(r_match), 'transfer': counts(trial),
            'by_field': dict(by_field), 'shared_fp_locations': sum((extra(left) & extra(r_match)).values()),
            'label_edits': sum(x != y for x, y in zip(hybrid, layout, strict=True)),
            'transfer_gained': len(c - a), 'transfer_lost': len(a - c)}


def summarize(records, ids):
    rows = [records[i] for i in ids]
    by_field = defaultdict(Counter)
    for row in rows:
        for ft, values in row['by_field'].items():
            by_field[ft].update(values)
    totals = sum(by_field.values(), Counter())
    metrics = {}
    for arm in ('layout', 'roberta', 'transfer'):
        tp, fp, fn = map(sum, zip(*(r[arm] for r in rows)))
        metrics[arm] = {'TP': tp, 'FP': fp, 'FN': fn, 'f1': f1(tp, fp, fn)}
    union = totals['both'] + totals['layout_only'] + totals['roberta_only']
    if (union != metrics['layout']['TP'] + totals['roberta_only']
            or union != metrics['roberta']['TP'] + totals['layout_only']
            or totals['neither'] + totals['roberta_only'] != metrics['layout']['FN']):
        raise ValueError('Gold coverage counts do not reconcile with matched fields.')
    return {'documents': len(ids), 'scores': metrics, 'overlap': {k: totals[k] for k in BUCKETS},
            'by_field': dict(by_field), 'gross_net_misses': totals['gross_net_misses'],
            'gross_net_recovered_by_roberta': totals['gross_net_recovered_by_roberta'],
            'document_oracle': document_oracle([(r['layout'], r['roberta']) for r in rows]),
            'gold_union': {'matched': union, 'missed': totals['neither'],
                           'coverage': union / (union + totals['neither']),
                           'ideal_add_only_f1': f1(union, metrics['layout']['FP'], totals['neither'])},
            **{k: sum(r[k] for r in rows) for k in
               ('shared_fp_locations', 'transfer_gained', 'transfer_lost', 'label_edits')}}


def compare(predictions, right, plan):
    from docile.dataset import CachingConfig, Dataset, Field, LIR_FIELDTYPES
    from docile.evaluation.evaluate import _validate_predictions
    from docile.evaluation.line_item_matching import get_lir_matches
    from docile.evaluation.pcc import get_document_pccs
    with ZipFile(ARCHIVE) as archive:
        ids = validation_ids(archive)
    dataset = Dataset('model-overlap', ARCHIVE, docids=ids, load_annotations=False,
                      load_ocr=False, cache_images=CachingConfig.OFF)
    parsed = {}
    for name, records in {**predictions, 'roberta': right}.items():
        if records.keys() != set(ids):
            raise ValueError(f'{name} must cover all 500 validation IDs.')
        parsed[name] = {i: [Field.from_dict({k: v for k, v in f.items() if k != 'groups'})
                            for f in fs if not f.get('use_only_for_ap')] for i, fs in records.items()}
        if any(f.fieldtype not in LIR_FIELDTYPES or f.line_item_id is None
               for fs in parsed[name].values() for f in fs):
            raise ValueError(f'Unexpected Task 2 field or missing row in {name}.')
        _validate_predictions(dataset, {'lir': parsed[name]})
    records = {name: {} for name in predictions}
    layouts = {}
    for n, doc in enumerate(dataset, 1):
        i = doc.docid
        with doc:
            pcc, gold = get_document_pccs(doc), doc.annotation.li_fields
            layouts[i] = doc.annotation.cluster_id
            r = parsed['roberta'][i]
            r_match = get_lir_matches(r, gold, pcc)[0]
            seen = {}
            for name in predictions:
                left = parsed[name][i]
                same = next((k for k in seen if seen[k] == left), None)
                records[name][i] = (records[same][i] if same else compare_document(gold, left, r, pcc, r_match))
                seen[name] = left
        if n % 100 == 0:
            print(f'Compared {n}/500 documents.', flush=True)
    zero, strict = plan['zero'], plan['strict']
    if (len(zero) != len(set(zero)) or len(strict) != len(set(strict)) or not set(strict) <= set(zero)
            or {i: layouts[i] for i in zero} != plan['holdout_layouts']):
        raise ValueError('Validation cohorts do not match the saved plan.')
    cohorts = {'validation': ids, 'zero': zero, 'strict': strict,
               'familiar': sorted(set(ids) - set(zero)), 'zero_excluding_schedule': [i for i in zero if layouts[i] != 938]}
    return {name: {group: summarize(rows, selected) for group, selected in cohorts.items()}
            for name, rows in records.items()}, records


def run(output, source=PREDICTIONS):
    if output.exists() or output.resolve().parent != RUNS.resolve():
        raise ValueError('Choose a fresh private folder under .local-runs/docile-organizer-reproduction.')
    if not source.is_file():
        raise ValueError('Run python -B -m tools.download_docile_roberta_predictions first.')
    plan = read(PLAN)
    prior = read(COMBINED / 'comparison.json')
    left = FROZEN / 'val_predictions_LIR.json'
    combined = COMBINED / 'combined-predictions.json'
    if (verify_archive() != plan['archive_sha256'] or sha256_file(PLAN) != prior['inputs_sha256'][PLAN.name]
            or sha256_file(left) != prior['inputs_sha256'][left.name]
            or sha256_file(combined) != prior['outputs_sha256'][combined.name]):
        raise ValueError('The archive, prediction files or cohort plan have changed.')
    results, records = compare({'frozen': read(left), 'combined': read(combined)}, read(source), plan)
    rb = results['frozen']['validation']['scores']['roberta']
    # Cross-check the published rounded validation metrics to catch an accidental wrong baseline.
    if (round(rb['f1'], 3), round(rb['TP'] / max(1, rb['TP'] + rb['FP']), 3),
            round(rb['TP'] / (rb['TP'] + rb['FN']), 3)) != (.701, .721, .683):
        print('Warning: these predictions differ from the published rounded RoBERTa validation metrics.')
    for arm in results:
        for cohort in ('validation', 'zero', 'strict'):
            base = results[arm][cohort]['scores']['layout']
            expected = prior['cohorts'][cohort]['scores'][arm]['lir']
            if any(base[k] != expected[k] for k in ('TP', 'FP', 'FN')):
                raise ValueError(f'Failed to reproduce {arm} on {cohort}.')
        for cohort, row in results[arm].items():
            print(arm, cohort, {k: round(v['f1'] * 100, 4) for k, v in row['scores'].items()},
                  row['overlap'], 'gross/net recovered', row['gross_net_recovered_by_roberta'],
                  'of', row['gross_net_misses'])
            if cohort in ('validation', 'zero', 'strict'):
                print('  Transfer gained/lost:', row['transfer_gained'], row['transfer_lost'],
                      '| Gold-assisted document choice F1: {:.2%} | Ideal addition F1: {:.2%}'.format(
                          row['document_oracle']['f1'], row['gold_union']['ideal_add_only_f1']))
    report = {'scope': 'Inspected DocILE validation. No official test inference.',
              'roberta_sha256': sha256_file(source), 'layout_sha256': sha256_file(left),
              'combined_sha256': sha256_file(combined), 'plan_sha256': sha256_file(PLAN),
              'archive_sha256': plan['archive_sha256'], 'code_sha256': sha256_file(Path(__file__)),
              'counts_order': ['TP', 'FP', 'FN'],
              'note': 'Document oracle and ideal add-only scores use gold. Transfer uses predictions only.',
              'results': results}
    with TemporaryDirectory(dir=RUNS) as temp:
        stage = Path(temp) / 'report'
        write_json(stage / 'per-document.json', records)
        write_json(stage / 'comparison.json', report)
        stage.rename(output)
    print('Private report:', output / 'comparison.json')


if __name__ == '__main__':
    from datetime import datetime
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--fetch', action='store_true', help='Prompt locally if predictions are missing.')
    parser.add_argument('--output', type=Path, default=RUNS / datetime.now().strftime('roberta-comparison-%Y%m%d-%H%M%S'))
    args = parser.parse_args()
    if args.fetch and not PREDICTIONS.exists():
        import subprocess
        import sys
        status = subprocess.run([sys.executable, '-B', '-m', 'tools.download_docile_roberta_predictions'],
                                cwd=ROOT)
        if status.returncode:
            parser.exit(status.returncode, 'Prediction download failed. No comparison was run.\n')
    try:
        run(args.output)
    except ValueError as error:
        parser.error(str(error))
