"""Score the paired first attempts from a complete EVAL-02 inference run."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from docile.dataset import CachingConfig, Dataset

from contracts.docile_adapter import to_docile
from contracts.validate import validate_extraction
from research.data.prepare_docile_pilot import ROOT, write_json
from research.data.shared_ocr import OCR_REVISION
from research.evaluation.freeze_experiment import ENVIRONMENTS, FINAL_SPLITS, OUTPUT, verify
from research.evaluation.prediction_policy import evaluation_view
from research.evaluation.run_eval02 import METHODS, RUN_ROOT, harness_hashes, schedule, workload
from research.evaluation.score_development import DevelopmentScorer, LABELS, metrics_with_support
from research.model.train_invoice_model import ARCHIVE, sha256_file


def read_json(path):
    return json.loads(path.read_bytes())


def check_run(directory, manifest):
    plan_path = directory / 'plan.json'
    plan = read_json(plan_path)
    if read_json(directory / 'inference-completed.json')['plan_sha256'] != sha256_file(plan_path):
        raise ValueError('Run plan differs from the completed inference plan.')
    if (
        plan['mode'] not in ('smoke', 'reserved') or plan['run_id'] != directory.name
        or plan['freeze_sha256'] != sha256_file(OUTPUT / 'manifest.json')
        or plan['harness_sources'] != harness_hashes()
        or plan['ids'] != workload(manifest, plan['mode'] == 'smoke')
        or any(plan[key] != manifest[key] for key in ('methods', 'warmup_order', 'resource_budget'))
    ):
        raise ValueError('The run differs from the frozen workload or recorded harness.')
    for split, repetition, method in schedule(plan['ids'], plan['resource_budget']):
        path = directory / split / str(repetition) / method
        attempts = read_json(path / 'attempts.json')
        ids = plan['ids'][split]
        if [attempt['document_id'] for attempt in attempts] != ids:
            raise ValueError('Each method and repetition must cover the same ordered document list.')
        for attempt in attempts:
            raw = path / 'extractions' / f"{attempt['document_id']}.json"
            if attempt['sha256'] != sha256_file(raw):
                raise ValueError('A raw prediction record differs from the runtime log.')
    return plan


def checked_view(record, document, settings, method):
    validate_extraction(record)
    actual = record['method']
    if (
        actual['configuration_id'] != settings['revision'] or actual['ocr']['revision'] != OCR_REVISION
        or actual['name'] != ('ocr_rules' if method == 'rules' else 'layoutlmv3')
        or (method == 'layoutlmv3' and actual['model_revision'] != f"sha256:{settings['checkpoint_sha256']}")
    ):
        raise ValueError('Raw extraction method differs from the freeze.')
    if record['document']['page_count'] is None and record['processing']['status'] == 'failed':
        # The scorer needs a page count even for worker failures with zero predictions.
        count = document.annotation.page_count
        record = {**record, 'document': {
            **record['document'], 'page_count': count,
            'pages': [{'page_index': index, 'status': 'failed'} for index in range(count)],
        }}
    return evaluation_view(record, settings['cutoffs']['KILE'], settings['cutoffs']['LIR'])


def score_split(directory, plan, manifest, split, output):
    ids = plan['ids'][split]
    documents = Dataset(
        f'eval02-{split}', ARCHIVE, docids=ids, load_annotations=False,
        load_ocr=False, cache_images=CachingConfig.OFF,
    )
    scorers = {method: DevelopmentScorer() for method in METHODS}
    exports = {method: {'KILE': {}, 'LIR': {}} for method in METHODS}
    slices = {'single_page': [], 'multiple_pages': []}
    for document in documents:
        with document:
            slice_name = 'single_page' if document.annotation.page_count == 1 else 'multiple_pages'
            slices[slice_name].append(document.docid)
            fingerprints = {'source_sha256': set(), 'ocr_sha256': set()}
            for method, scorer in scorers.items():
                record = read_json(directory / split / '1' / method / 'extractions' / f'{document.docid}.json')
                fingerprints['source_sha256'].add(record['document']['source_sha256'])
                fingerprints['ocr_sha256'].add(record['method']['ocr']['input_sha256'])
                scored = checked_view(record, document, manifest['methods'][method], method)
                scorer.add(scored, document)
                for task in LABELS:
                    if document.docid in scorer.matchings[task]:
                        exports[method][task][document.docid] = [
                            field for field in to_docile(scored, task)[document.docid]
                            if field['fieldtype'] in LABELS[task]
                        ]
            if any(len(values - {None}) > 1 for values in fingerprints.values()):
                raise ValueError('The paired methods used different document inputs.')
    for task in LABELS:
        if list(scorers['rules'].matchings[task]) != list(scorers['layoutlmv3'].matchings[task]):
            raise ValueError('The methods have different scoring denominators.')

    reports = {}
    for method, scorer in scorers.items():
        base = directory / split / '1' / method
        attempts = read_json(base / 'attempts.json')
        report, counts, examples = scorer.report()
        report['reliability'] = {
            'attempts': len(attempts),
            'statuses': dict(Counter(attempt['status'] for attempt in attempts)),
            'error_documents_by_code': dict(Counter(code for attempt in attempts for code in attempt['error_codes'])),
        }
        report['page_slices'] = {}
        for name, slice_ids in slices.items():
            report['page_slices'][name] = {}
            for task in LABELS:
                matching = {docid: scorer.matchings[task][docid]
                            for docid in slice_ids if docid in scorer.matchings[task]}
                report['page_slices'][name][task] = {
                    'documents': len(matching), 'metrics': metrics_with_support(matching) if matching else None,
                }
        location = output / split / method
        write_json(location / 'scores.json', report)
        write_json(location / 'counts_by_document.json', counts)
        write_json(location / 'diagnostic_examples.json', examples)
        for task in LABELS:
            write_json(location / f'{task.lower()}_predictions.json', exports[method][task])
            write_json(location / f'{task.lower()}_matchings.json', {
                docid: matching.to_dict() for docid, matching in scorer.matchings[task].items()
            })
        reports[method] = {
            task: {
                'documents': data['documents'], **data['metrics'],
                'exact_text_by_field': data['text_values'],
            } for task, data in report['tasks'].items()
        }
    rules_f1 = reports['rules']['LIR']['f1']
    model_f1 = reports['layoutlmv3']['LIR']['f1']
    return {
        'documents': len(ids), 'methods': reports,
        'lir_difference_percentage_points': None if rules_f1 is None or model_f1 is None
        else 100 * (model_f1 - rules_f1),
    }


def nearest_rank(samples, proportion):
    return sorted(samples)[math.ceil(proportion * len(samples)) - 1] if samples else None


def timing_summary(directory, plan):
    primary = next(iter(FINAL_SPLITS))
    if primary not in plan['ids']:
        return None
    total = {}
    for method in METHODS:
        completed, attempts, repetitions = [], [], []
        for repetition in range(1, plan['resource_budget']['primary_repetitions'] + 1):
            path = directory / primary / str(repetition) / method
            batch = read_json(path / 'attempts.json')
            attempts.extend(batch)
            completed.extend(row['extraction_seconds'] for row in batch if row['status'] == 'completed')
            events = [json.loads(line) for line in (path / 'runtime.jsonl').read_text(encoding='utf-8').splitlines()]
            repetitions.append({
                'repetition': repetition,
                'startup_seconds': [event['seconds'] for event in events if event['event'] == 'startup'],
                'peak_working_set_bytes': max(row['peak_working_set_bytes'] for row in batch),
            })
        total[method] = {
            'attempts': len(attempts), 'failures': len(attempts) - len(completed),
            'failure_rate': 1 - len(completed) / len(attempts),
            'completed_p50_seconds': nearest_rank(completed, 0.50),
            'completed_p95_seconds': nearest_rank(completed, 0.95), 'repetitions': repetitions,
        }
    return total


def score(directory):
    expected_python = ROOT / ENVIRONMENTS['scoring'] / 'Scripts' / 'python.exe'
    if Path(sys.executable).resolve() != expected_python.resolve():
        raise ValueError('Run scoring with the frozen DATA-05 environment.')
    directory = directory.resolve()
    if directory.parent != RUN_ROOT.resolve() or (directory / 'scoring').exists():
        raise ValueError('Select an unscored EVAL-02 run directory.')
    manifest = verify()
    plan = check_run(directory, manifest)
    with TemporaryDirectory(dir=directory) as stage:
        output = Path(stage) / 'scoring'
        report = {
            'mode': plan['mode'], 'plan_sha256': sha256_file(directory / 'plan.json'),
            'splits': {split: score_split(directory, plan, manifest, split, output) for split in plan['ids']},
            'primary_timing': timing_summary(directory, plan),
        }
        write_json(output / 'summary.json', report)
        output.rename(directory / 'scoring')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-dir', type=Path, required=True)
    args = parser.parse_args()
    report = score(args.run_dir)
    print(f"Private scores: {args.run_dir / 'scoring' / 'summary.json'}")
    for split, data in report['splits'].items():
        print(f"{split} LIR difference (percentage points): {data['lir_difference_percentage_points']}")


if __name__ == '__main__':
    main()
