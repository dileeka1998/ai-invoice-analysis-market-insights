"""Validate the RoBERTa-led extension and export a blind pair. No portal operations."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from research.data.prepare_docile_pilot import write_json
from research.model.train_invoice_model import ARCHIVE, sha256_file, verify_archive
from tools.docile_blind_export import TEST_ARCHIVE, test_ids
from tools.docile_boundary_rows import DATE, date_variants
from tools.docile_ensemble_trial import CONFIDENCE, LAYOUT, PLAN, PREDICTIONS, RUNS, cohorts, parse, predict, read, split_units
from tools.docile_organizer_reproduction import organizer_source, poppler_directory, signatures
from tools.docile_organizer_test_pair import make_submission
from tools.docile_roberta_inference import SafeError, checkpoint, infer, inference_code
from tools.docile_schedule_dates import filter_dates, schedule_markers
from tools.docile_validation_row_study import validation_ids

STUDY = RUNS / 'boundary-rows-20261215-232508'
CONTROL = RUNS / 'ensemble-20261215-231728'
OLD = RUNS / 'official-column-merge-20261215-141311-031'
COLUMN = OLD / 'full' / 'organizer-column-merge-lir.json'
UPSTREAM = RUNS / 'upstream'
ARMS = ('spots', 'priced')
LOCK_HASH = '41ee7dce43f22c6f68760370816cf96bb278ba43b065478cb0dfa9e62a6adc24'
COLUMN_HASH = 'c619d8b2f1314a70ac2efb4a483756be043f321e5a1bcd9984c503abb792dc1e'


def dataset(archive, ids):
    from docile.dataset import CachingConfig, Dataset
    return Dataset('paired-export', archive, docids=ids, load_annotations=False,
                   load_ocr=False, cache_images=CachingConfig.OFF)


def prepare():
    source, revision = organizer_source(UPSTREAM)
    source = source.with_name('docile_inference_NER_multilabel.py')
    inference_code(source.read_text(encoding='utf-8'))
    previous = read(OLD / 'lock.json')
    control, study = read(CONTROL / 'comparison.json'), read(STUDY / 'comparison.json')
    if (sha256_file(OLD / 'lock.json') != LOCK_HASH or sha256_file(COLUMN) != COLUMN_HASH
            or sha256_file(TEST_ARCHIVE) != previous['test_archive_sha256']
            or revision != previous['upstream_revision']
            or subprocess.check_output(['git', '-C', str(UPSTREAM), 'status', '--porcelain',
                                        '--untracked-files=no'], text=True).strip()):
        raise ValueError('The prior LayoutLMv3 export, test archive or upstream checkout changed.')
    inputs = {'archive_sha256': verify_archive(), 'roberta_sha256': sha256_file(PREDICTIONS),
              'combined_sha256': sha256_file(LAYOUT), 'plan_sha256': sha256_file(PLAN)}
    if (inputs != control['inputs'] or study['prior_sha256'] != sha256_file(CONTROL / 'comparison.json')
            or study['base_sha256'] != control['outputs_sha256']['spots-predictions.json']):
        raise ValueError('Development inputs or baseline report changed.')
    for report in (control, study):
        for name, digest in report['code_sha256'].items():
            if sha256_file(Path(__file__).with_name(name)) != digest:
                raise ValueError(f'Development source changed: {name}')
    with ZipFile(ARCHIVE) as val, ZipFile(TEST_ARCHIVE) as test:
        validation, blind = validation_ids(val), test_ids(test, val)
    layout = read(COLUMN)
    if layout.keys() != set(blind):
        raise ValueError('Layout predictions must cover all 1,000 official test invoices.')
    lock = {'scope': 'Secondary RoBERTa-led ensemble, SPOTS control vs priced date correction',
            'inputs': inputs, 'study_sha256': sha256_file(STUDY / 'comparison.json'),
            'previous_lock_sha256': LOCK_HASH, 'layout_test_sha256': COLUMN_HASH,
            'test_sha256': previous['test_archive_sha256'], 'revision': revision,
            'code': {n: sha256_file(Path(__file__).with_name(n)) for n in
                     (Path(__file__).name, 'docile_roberta_inference.py', 'docile_organizer_test_pair.py',
                      'docile_organizer_reproduction.py', 'docile_blind_export.py',
                      'download_docile_roberta_predictions.py')}}
    return source, validation, blind, layout, lock


def variants(doc, raw, layout, pcc, *, validation):
    pages = doc.ocr.content['pages']
    if not validation:
        # The previous blind column-merge export already contains the guarded description joins.
        layout, _ = filter_dates(layout, [schedule_markers(p) for p in pages])
    arms, edits = predict(raw, layout, pcc, pages, ())
    words = {p: doc.ocr.get_all_words(page=p, snapped=True, use_cached_snapping=True)
             for p in {f.page for f in arms['cleaned'] if f.fieldtype == DATE}}
    _, _, priced, actions = date_variants(arms['spots'], words, pcc)
    result = {'spots': arms['spots'], 'priced': priced}
    if validation:
        # Same primary predictions and post-processing. Remove only the agreement exception.
        threshold = [f for f in arms['cleaned'] if f.score is not None and f.score >= CONFIDENCE]
        for name, source in [('confidence_only', threshold), ('roberta_rules', arms['cleaned'])]:
            split, _ = split_units(source)
            result[name] = date_variants(split, words, pcc)[2]
        result['raw'] = arms['roberta']
    if ([f for f in priced if f.fieldtype != DATE] != [f for f in arms['spots'] if f.fieldtype != DATE]
            or len(priced) - len(arms['spots']) != actions['priced']):
        raise ValueError('Paired export invariant failed.')
    return result, Counter(spots=edits['spots_splits']['spots'], priced=actions['priced'])


def validate(ids, records, *, cached):
    from docile.evaluation.evaluate import compute_metrics
    from docile.evaluation.line_item_matching import get_lir_matches
    from docile.evaluation.pcc import get_document_pccs
    from tools.docile_matched_run import bootstrap
    from tools.docile_roberta_comparison import counts
    layout, released = read(LAYOUT), read(PREDICTIONS)
    ref = read(STUDY / 'comparison.json')
    if set(ids) != records.keys():
        raise ValueError('Validation ID mismatch.')
    matches = {k: {} for k in (*ARMS, 'confidence_only', 'roberta_rules', 'raw')}
    layouts = {}
    for doc in dataset(ARCHIVE, ids):
        i = doc.docid
        with doc:
            pcc = get_document_pccs(doc)
            arms, _ = variants(doc, records[i], layout[i], pcc, validation=True)
            gold = doc.annotation.li_fields
            layouts[i] = doc.annotation.cluster_id
            for arm, fs in arms.items():
                matches[arm][i] = get_lir_matches(fs, gold, pcc)[0]
    identical = sum(signatures(records[i]) == signatures(released[i]) for i in ids)
    report = {'documents': len(ids), 'identical_roberta_documents': identical, 'cohorts': {}}
    groups = cohorts(ids, layouts, read(PLAN)) if len(ids) == 500 else {'smoke': ids}
    for group, selected in groups.items():
        scores = {arm: compute_metrics({i: m[i] for i in selected}) for arm, m in matches.items()}
        if cached:
            for arm, key in [('spots', 'base'), ('priced', 'priced')]:
                expected = ref['cohorts'][group]['scores'][key]['lir']
                if any(expected[k] != scores[arm][k] for k in ('TP', 'FP', 'FN')):
                    raise ValueError(f'Cached replay mismatch for {arm} on {group}.')
        row = {'scores': scores}
        if group != 'smoke':
            comparison = {'frozen': 'confidence_only', 'control': 'roberta_rules', 'treatment': 'priced'}
            stats = {label: {i: counts(matches[arm][i]) for i in selected} for label, arm in comparison.items()}
            ci = bootstrap(stats, layouts, selected)
            row['priced_gain_pp'] = {comparison[k]: {'gain': 100 * (scores['priced']['f1'] -
                                                        scores[comparison[k]]['f1']), 'layout_95_pct': v}
                                     for k, v in ci.items()}
        report['cohorts'][group] = row
        print(group, {k: round(v['f1'] * 100, 4) for k, v in scores.items()}, flush=True)
    print('Identical RoBERTa documents:', identical, '/', len(ids))
    return report


def gate(report, smoke):
    n = 5 if smoke else 500
    if report['documents'] != n or report['identical_roberta_documents'] < (.8 if smoke else .98) * n:
        raise ValueError('RoBERTa row and box reproduction missed the local agreement threshold.')
    if not smoke:
        scores = report['cohorts']['validation']['scores']
        targets = {'raw': .701240, 'spots': .734127, 'priced': .757694}
        if any(abs(scores[k]['f1'] - v) > .001 for k, v in targets.items()):
            raise ValueError('Validation F1 drift exceeds the local 0.10 percentage-point tolerance.')


def export(ids, raw, layout, output, smoke, lock):
    from docile.evaluation.pcc import get_document_pccs
    if len(ids) != (5 if smoke else 1000) or set(ids) != raw.keys() or not set(ids) <= layout.keys():
        raise ValueError('Invalid test coverage.')
    docs = dataset(TEST_ARCHIVE, ids)
    predictions = {a: {} for a in ARMS}
    totals = Counter()
    for doc in docs:
        i = doc.docid
        with doc:
            arms, edits = variants(doc, raw[i], layout[i], get_document_pccs(doc), validation=False)
            totals.update(edits)
            totals['changed_documents'] += int(bool(edits['priced']))
            for name, fields in arms.items():
                predictions[name][i] = [f.to_dict() for f in fields]
    with TemporaryDirectory(dir=output.parent) as tmp:
        stage = Path(tmp) / 'pair'
        files = {}
        for arm, records in predictions.items():
            submission = make_submission(docs, records)
            filename = ('smoke-' if smoke else '') + f'ensemble-{arm}-lir.json'
            write_json(stage / filename, submission)
            files[filename] = {'sha256': sha256_file(stage / filename), 'fields': sum(map(len, submission.values()))}
        summary = {'scope': 'five-document smoke only' if smoke else 'blind test paired export',
                   'documents': len(ids), 'full_test_coverage': not smoke,
                   'lock_sha256': sha256_file(lock), 'actions': totals, 'prediction_files': files}
        write_json(stage / 'summary.json', summary)
        stage.rename(output)
    print('Private export:', output, summary)


def run(stage, root):
    if root.resolve().parent != RUNS.resolve():
        raise ValueError('Choose a private run folder under the organizer directory.')
    source, val, test, layout, lock = prepare()
    root.mkdir(exist_ok=True)
    if stage == 'check':
        target = root / 'cached-validation.json'
        if target.exists():
            raise ValueError('Choose a fresh run folder.')
        write_json(target, validate(val, read(PREDICTIONS), cached=True))
        print('Cached validation:', target)
        return

    import torch
    import transformers
    torch.set_num_threads(4)
    poppler = poppler_directory(None, UPSTREAM)
    lock.update(torch=torch.__version__, transformers=transformers.__version__, checkpoint=checkpoint())
    for binary, digest in read(OLD / 'lock.json')['poppler_sha256'].items():
        if sha256_file(Path(shutil.which(binary, path=poppler))) != digest:
            raise ValueError('Poppler differs from the frozen LayoutLMv3 export.')
    frozen = root / 'lock.json'
    if stage == 'smoke' and not frozen.exists():
        write_json(frozen, lock)
    if not frozen.exists() or read(frozen) != lock:
        raise ValueError('Run smoke first. Use a new folder if inputs or code changed.')
    smoke = stage == 'smoke'
    if not smoke:
        verify_smoke(root, frozen)
    out = root / stage
    if out.exists():
        raise ValueError('This export already exists.')
    val, test = (val[:5], test[:5]) if smoke else (val, test)
    val_records = infer(source, dataset(ARCHIVE, val), ARCHIVE, 'val', poppler)
    report = validate(val, val_records, cached=False)
    write_json(root / f'{stage}-validation.json', report)
    gate(report, smoke)
    raw = infer(source, dataset(TEST_ARCHIVE, test), TEST_ARCHIVE, 'test', poppler)
    export(test, raw, layout, out, smoke, frozen)


def verify_smoke(root, frozen):
    if not (root / 'smoke/summary.json').is_file():
        raise ValueError('Complete the smoke export first.')
    summary = read(root / 'smoke/summary.json')
    if summary['documents'] != 5 or summary['lock_sha256'] != sha256_file(frozen):
        raise ValueError('Smoke export and lock differ.')
    gate(read(root / 'smoke-validation.json'), True)


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('check', 'smoke', 'full'))
    parser.add_argument('--run', type=Path, required=True)
    args = parser.parse_args()
    try:
        run(args.stage, args.run)
    except (SafeError, ValueError) as exc:
        parser.error(str(exc))
