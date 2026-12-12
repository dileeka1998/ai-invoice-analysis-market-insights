"""Analyze the frozen EVAL-02 results without reopening invoices."""
import argparse
from collections import Counter
from itertools import chain
from math import isclose
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

from research.data.prepare_docile_pilot import ROOT, write_json
from research.evaluation.freeze_experiment import FINAL_SPLITS, OUTPUT, verify
from research.evaluation.run_eval02 import METHODS, RUN_ROOT, schedule
from research.evaluation.score_eval02 import check_run, nearest_rank, read_json, timing_summary
from research.model.train_invoice_model import sha256_file

COUNTS = ('TP', 'FP', 'FN')
PRIMARY = next(iter(FINAL_SPLITS))
TASKS = ('KILE', 'LIR')


def micro_f1(tp, fp, fn):
    return 2 * tp / (2 * tp + fp + fn)


def interpolated_percentile(ordered, probability):
    index = probability * (len(ordered) - 1)
    lower = int(index)
    upper = min(lower + 1, len(ordered) - 1)
    return ordered[lower] + (index - lower) * (ordered[upper] - ordered[lower])


def checked_pairs(rules, model):
    if not rules or set(rules) != set(model):
        raise ValueError('The paired counts must contain the same eligible documents.')
    pairs = []
    for docid in sorted(rules):
        entries = [rules[docid], model[docid]]
        if any(set(row) != set(COUNTS) or any(type(value) is not int or value < 0 for value in row.values())
               for row in entries):
            raise ValueError('Document counts must contain nonnegative integer TP, FP, and FN.')
        support = rules[docid]['TP'] + rules[docid]['FN']
        if support <= 0 or support != model[docid]['TP'] + model[docid]['FN']:
            raise ValueError('Each paired LIR document must have identical positive gold support.')
        pairs.append(tuple(row[key] for row in entries for key in COUNTS))
    return pairs


def difference(totals):
    return 100 * (micro_f1(*totals[3:]) - micro_f1(*totals[:3]))


def paired_interval(pairs, settings):
    size = len(pairs)
    totals = tuple(map(sum, zip(*pairs)))
    generator = Random(settings['seed'])
    replicates = []
    for _ in range(settings['paired_document_resamples']):
        sample = [pairs[generator.randrange(size)] for _ in range(size)]
        replicates.append(difference(tuple(map(sum, zip(*sample)))))
    replicates.sort()
    tail = (1 - settings['confidence']) / 2
    return {
        'documents': size, 'observed_percentage_points': difference(totals),
        'rules_counts': dict(zip(COUNTS, totals[:3])), 'layoutlmv3_counts': dict(zip(COUNTS, totals[3:])),
        'rules_f1': micro_f1(*totals[:3]), 'layoutlmv3_f1': micro_f1(*totals[3:]),
        'interval_percentage_points': [
            interpolated_percentile(replicates, tail),
            interpolated_percentile(replicates, 1 - tail),
        ],
        **settings,
    }


def primary_result(directory, summary, settings, ids):
    paths = [directory / 'scoring' / PRIMARY / method / 'counts_by_document.json' for method in METHODS]
    counts = [read_json(path)['LIR'] for path in paths]
    pairs = checked_pairs(*counts)
    if not set(counts[0]) <= set(ids):
        raise ValueError('Paired LIR invoices must belong to the frozen primary set.')
    result = paired_interval(pairs, settings)
    saved = summary['splits'][PRIMARY]
    for method in METHODS:
        task = saved['methods'][method]['LIR']
        if (
            task['documents'] != result['documents']
            or {key: task[key] for key in COUNTS} != result[f'{method}_counts']
            or not isclose(task['f1'], result[f'{method}_f1'], abs_tol=1e-12, rel_tol=0)
        ):
            raise ValueError('The paired counts do not reproduce the EVAL-02 scores.')
    if not isclose(saved['lir_difference_percentage_points'], result['observed_percentage_points'],
                   abs_tol=1e-12, rel_tol=0):
        raise ValueError('The paired counts do not reproduce the EVAL-02 difference.')
    return result, {method: sha256_file(path) for method, path in zip(METHODS, paths)}


def contrast(rules, model):
    if rules['documents'] != model['documents']:
        raise ValueError('The two methods must share the same scoring denominator.')
    rules_f1 = rules['f1']
    model_f1 = model['f1']
    return {
        'eligible_invoices': rules['documents'], 'rules_f1': rules_f1,
        'layoutlmv3_f1': model_f1, 'difference_percentage_points':
        None if rules_f1 is None or model_f1 is None else 100 * (model_f1 - rules_f1),
    }


def descriptive_results(directory, summary):
    results = {}
    for split, split_summary in summary['splits'].items():
        rules, model = (split_summary['methods'][method] for method in METHODS)
        rule_slices, model_slices = (
            read_json(directory / 'scoring' / split / method / 'scores.json')['page_slices'] for method in METHODS
        )
        slices = {}
        for name in ('single_page', 'multiple_pages'):
            slices[name] = {}
            for task in TASKS:
                views = [data[name][task] for data in (rule_slices, model_slices)]
                slices[name][task] = contrast(*[
                    {'documents': view['documents'],
                     'f1': view['metrics']['f1'] if view['metrics'] is not None else None}
                    for view in views
                ])
        results[split] = {'tasks': {task: contrast(rules[task], model[task]) for task in TASKS},
                          'page_slices': slices}
    return results


def resource_results(directory, plan, manifest, summary):
    primary = timing_summary(directory, plan)
    if primary != summary['primary_timing']:
        raise ValueError('Timing logs do not reproduce the EVAL-02 primary summary.')
    batches = {split: {method: [] for method in METHODS} for split in plan['ids']}
    for split, repetition, method in schedule(plan['ids'], plan['resource_budget']):
        batch = read_json(directory / split / str(repetition) / method / 'attempts.json')
        batches[split][method].append(batch)

    by_split = {}
    for split, methods in batches.items():
        by_split[split] = {}
        for method, repetitions in methods.items():
            attempts = list(chain.from_iterable(repetitions))
            completed = [row for row in attempts if row['status'] == 'completed']
            validation = [row['validation_serialization_seconds'] for row in completed]
            by_split[split][method] = {
                'attempts': len(attempts), 'statuses': dict(Counter(row['status'] for row in attempts)),
                'error_documents_by_code': dict(Counter(code for row in attempts for code in row['error_codes'])),
                'completed_extraction_seconds_total': sum(row['extraction_seconds'] for row in completed),
                'attempt_wall_seconds_total': sum(row['wall_seconds'] for row in attempts),
                'validation_and_serialization_p50_seconds': nearest_rank(validation, 0.5),
                'validation_and_serialization_p95_seconds': nearest_rank(validation, 0.95),
                'peak_working_set_bytes_by_repetition': [
                    max(row['peak_working_set_bytes'] for row in batch) for batch in repetitions
                ],
            }

    checkpoint = manifest['methods']['layoutlmv3']
    training_path = (ROOT / checkpoint['checkpoint']).with_name('training.json')
    training = read_json(training_path)
    if any(training[key] != checkpoint[frozen] for key, frozen in (
        ('checkpoint_sha256', 'checkpoint_sha256'), ('completed_steps', 'training_updates'), ('seed', 'training_seed'),
    )):
        raise ValueError('Training cost record does not identify the frozen checkpoint.')
    training_cost = {key: training[key] for key in (
        'device', 'training_seconds', 'peak_working_set_bytes', 'completed_steps', 'batch_size', 'threads',
        'checkpoint_sha256', 'seed',
    )}
    training_cost.update(accelerator_peak_memory_bytes=None, recorded_compute_spend=None,
                         training_host_recorded=False)
    return {
        'hardware': {key: plan[key] for key in ('platform', 'processor', 'logical_cpus')},
        'runtimes': manifest['runtimes'], 'resource_budget': plan['resource_budget'],
        'primary_inference': primary, 'inference_by_split': by_split,
        'layoutlmv3_training': training_cost, 'rules_training': 'No training required.',
        'live_ocr_end_to_end_seconds': None, 'inference_recorded_compute_spend': None,
    }, sha256_file(training_path)


def analyze(directory):
    directory = directory.resolve()
    if directory.parent != RUN_ROOT.resolve():
        raise ValueError('Select an EVAL-02 run directory.')
    manifest = verify()
    plan = check_run(directory, manifest)
    summary_path = directory / 'scoring' / 'summary.json'
    summary = read_json(summary_path)
    if (
        plan['mode'] != 'reserved' or summary['mode'] != 'reserved'
        or summary['plan_sha256'] != sha256_file(directory / 'plan.json')
        or set(summary['splits']) != set(FINAL_SPLITS)
    ):
        raise ValueError('EVAL-03 requires the scored reserved EVAL-02 run.')
    primary, count_hashes = primary_result(
        directory, summary, manifest['scoring']['bootstrap'], plan['ids'][PRIMARY],
    )
    resources, training_hash = resource_results(directory, plan, manifest, summary)
    return {
        'primary_lir': primary, 'descriptive_accuracy': descriptive_results(directory, summary),
        'resources': resources, 'evidence': {
            'eval01_manifest_sha256': sha256_file(OUTPUT / 'manifest.json'),
            'eval02_plan_sha256': summary['plan_sha256'], 'eval02_scores_sha256': sha256_file(summary_path),
            'primary_counts_sha256': count_hashes, 'training_record_sha256': training_hash,
        },
    }


def publish(directory, report):
    output = directory / 'analysis' / 'eval03.json'
    output.parent.mkdir(exist_ok=True)
    if output.exists():
        if read_json(output) != report:
            raise ValueError('Existing EVAL-03 report differs from these results.')
    else:
        with TemporaryDirectory(dir=output.parent) as stage:
            staged = Path(stage) / output.name
            write_json(staged, report)
            staged.rename(output)
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-dir', type=Path, required=True)
    args = parser.parse_args()
    report = analyze(args.run_dir)
    print(f'Private report: {publish(args.run_dir, report)}')
    result = report['primary_lir']
    lower, upper = result['interval_percentage_points']
    print(f"Primary LIR difference: {result['observed_percentage_points']:+.2f} pp "
          f"({result['confidence']:.0%} paired interval {lower:+.2f} to {upper:+.2f} pp, "
          f"n={result['documents']})")


if __name__ == '__main__':
    main()
