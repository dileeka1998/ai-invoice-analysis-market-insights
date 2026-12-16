"""Fit on DocILE fitting annotations and score independent boundary and row changes on validation."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from datetime import datetime
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from docile.dataset import CachingConfig, Dataset, Field
from docile.evaluation.evaluate import compute_metrics
from docile.evaluation.line_item_matching import get_lir_matches
from docile.evaluation.pcc import get_document_pccs

from research.data.prepare_docile_pilot import write_json
from research.model.train_invoice_model import ARCHIVE, sha256_file, verify_archive
from tools import docile_boundary_rows as rules
from tools.docile_ensemble_trial import PLAN, RUNS, cohorts, parse, read, validation_ids
from tools.docile_matched_run import bootstrap
from tools.docile_organizer_finetune import fitting_order
from tools.docile_roberta_comparison import counts

BASE = RUNS / 'ensemble-20261215-231728'
ARMS = ('base', 'stacked', 'weekday', 'rows', 'stacked_rows', 'priced')


def training_documents(archive, ids):
    for i in ids:
        records = json.loads(archive.read(f'annotations/{i}.json'))['line_item_extractions']
        yield [Field.from_dict(record) for record in records]


def predict(fields, words, pcc, weights):
    stacked, weekday, priced, changes = rules.date_variants(fields, words, pcc)
    rows, row_changes = rules.regroup(fields, weights)
    combined, combined_changes = rules.regroup(stacked, weights)
    changes.update(row_changes)
    changes.update({f'combined_{k}': v for k, v in combined_changes.items()})
    return {'base': fields, 'stacked': stacked, 'weekday': weekday, 'rows': rows,
            'stacked_rows': combined, 'priced': priced}, changes


def summarize(ids, layouts, matches, records):
    scores, per_doc, edits = {}, {}, {}
    for arm in ARMS:
        subset = {i: matches[arm][i] for i in ids}
        per_doc[arm] = {i: counts(m) for i, m in subset.items()}
        scores[arm] = {'lir': compute_metrics(subset)}
        for ft in (rules.DATE, rules.DESCRIPTION):
            scores[arm][ft] = compute_metrics({i: m.filter(fieldtype=ft) for i, m in subset.items()})
    for action in ('stacked', 'weekday', 'priced', 'merge', 'split', 'combined_merge', 'combined_split'):
        changed = [i for i in ids if records[i]['actions'][action]]
        edits[action] = {'events': sum(records[i]['actions'][action] for i in changed),
                         'documents': len(changed), 'documents_by_layout': Counter(layouts[i] for i in changed)}
    intervals = {}
    for arm in ('rows', 'stacked_rows', 'priced', 'stacked', 'weekday'):
        ci = bootstrap({'frozen': per_doc['base'], 'control': per_doc['stacked'],
                        'treatment': per_doc[arm]}, layouts, ids)
        for label, ref in [('frozen', 'base'), ('control', 'stacked')]:
            if label == 'control' and arm not in ('stacked_rows', 'priced'):
                continue
            intervals[f'{arm}_vs_{ref}'] = {
                'gain_pp': 100 * (scores[arm]['lir']['f1'] - scores[ref]['lir']['f1']),
                'paired_layout_95_pct_pp': ci[label]}
    return {'documents': len(ids), 'layouts': len({layouts[i] for i in ids}),
            'scores': scores, 'changes': edits, 'comparisons': intervals}


def run(base, output):
    if output.exists() or output.resolve().parent != RUNS.resolve():
        raise ValueError('Use a new directory directly under the private organizer run folder.')
    if base.resolve().parent != RUNS.resolve():
        raise ValueError('Use a local validation ensemble run.')
    path = base / 'spots-predictions.json'
    prior = read(base / 'comparison.json')
    fitting = sorted(fitting_order())
    if (sha256_file(path) != prior['outputs_sha256'][path.name]
            or verify_archive() != prior['inputs']['archive_sha256']
            or sha256_file(PLAN) != prior['inputs']['plan_sha256']
            or hashlib.sha256(json.dumps(fitting).encode()).hexdigest() != prior['fitting_ids_sha256']):
        raise ValueError('The baseline predictions, archive, fitting split or cohort plan changed.')
    plan, original = read(PLAN), read(path)
    with ZipFile(ARCHIVE) as archive:
        ids = validation_ids(archive)
        if original.keys() != set(ids) or set(fitting).intersection(ids):
            raise ValueError('Expected full validation coverage disjoint from fitting.')
        model = rules.fit(training_documents(archive, fitting))
    print('Fitted pairs:', model['pairs'], 'positive:', model['positive_pairs'], flush=True)
    data = Dataset('boundary-rows-validation', ARCHIVE, docids=ids, load_annotations=False,
                   load_ocr=False, cache_images=CachingConfig.OFF)
    predictions = {arm: {} for arm in ARMS if arm != 'base'}
    layouts, matches, records = {}, defaultdict(dict), {}
    for n, doc in enumerate(data, 1):
        i = doc.docid
        with doc:
            fields = parse(original[i])
            pcc = get_document_pccs(doc)
            pages = {f.page for f in fields if f.fieldtype == rules.DATE}
            words = {p: doc.ocr.get_all_words(page=p, snapped=True, use_cached_snapping=True)
                     for p in pages}
            arms, changes = predict(fields, words, pcc, model['weights'])
            for arm in predictions:
                predictions[arm][i] = [f.to_dict() for f in arms[arm]]
            gold = doc.annotation.li_fields
            layouts[i] = doc.annotation.cluster_id
            cache = {}
            for arm, fs in arms.items():
                key = tuple(fs)
                if key not in cache:
                    cache[key] = get_lir_matches(fs, gold, pcc)[0]
                matches[arm][i] = cache[key]
            records[i] = {'actions': changes, 'counts': {arm: counts(matches[arm][i]) for arm in ARMS}}
        if n % 100 == 0:
            print(f'Scored {n}/{len(ids)} validation invoices.', flush=True)

    results = {}
    for group, selected in cohorts(ids, layouts, plan).items():
        result = summarize(selected, layouts, matches, records)
        expected = prior['cohorts'][group]['scores']['spots']['lir']
        if any(result['scores']['base']['lir'][k] != expected[k] for k in ('TP', 'FP', 'FN')):
            raise ValueError(f'Baseline mismatch on {group}.')
        print(group, {k: round(s['lir']['f1'] * 100, 4) for k, s in result['scores'].items()})
        results[group] = result
    print('Actions:', results['validation']['changes'])
    report = {'scope': 'Exploratory DocILE validation only. No official test data.',
              'base_run': base.name, 'base_sha256': sha256_file(path),
              'prior_sha256': sha256_file(base / 'comparison.json'),
              'archive_sha256': prior['inputs']['archive_sha256'], 'plan_sha256': sha256_file(PLAN),
              'fitting_ids_sha256': prior['fitting_ids_sha256'], 'fitting_documents': len(fitting),
              'code_sha256': {name: sha256_file(Path(__file__).with_name(name)) for name in
                              (Path(__file__).name, 'docile_boundary_rows.py', 'docile_ensemble_trial.py',
                               'docile_matched_run.py', 'docile_roberta_comparison.py')},
              'thresholds': {'split_max': rules.SPLIT_MAX, 'merge_min': rules.MERGE_MIN, 'window': rules.WINDOW},
              'cohorts': results, 'counts_order': ['TP', 'FP', 'FN']}
    with TemporaryDirectory(dir=RUNS) as temp:
        stage = Path(temp) / 'results'
        write_json(stage / 'row-model.json', model)
        write_json(stage / 'per-document.json', records)
        for name, items in predictions.items():
            write_json(stage / f'{name}-predictions.json', items)
        report['outputs_sha256'] = {p.name: sha256_file(p) for p in stage.glob('*.json')}
        write_json(stage / 'comparison.json', report)
        stage.rename(output)
    print('Private report:', output / 'comparison.json')


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, default=BASE)
    parser.add_argument('--output', type=Path, default=RUNS / datetime.now().strftime('boundary-rows-%Y%m%d-%H%M%S'))
    args = parser.parse_args()
    try:
        run(args.base, args.output)
    except ValueError as error:
        parser.error(str(error))
