"""Replay the 600-update model on the original EVAL-02 unseen-layout invoices."""
import argparse
import json
from pathlib import Path
from shutil import copyfile
import sys
from tempfile import TemporaryDirectory
from uuid import uuid4

from research.data.prepare_docile_pilot import ROOT, write_json
from research.evaluation.freeze_experiment import ENVIRONMENTS, FINAL_SPLITS, OUTPUT, verify
from research.evaluation.run_eval02 import RUN_ROOT, evaluate_worker, harness_hashes, workload
from research.model.train_invoice_model import private_run, sha256_file, verified_checkpoint


STUDY = ROOT / '.local-runs' / 'layoutlmv3-checkpoint-study'
LOCK = STUDY / 'candidate-600.json'
PRIMARY = next(iter(FINAL_SPLITS))


def read(path):
    return json.loads(path.read_bytes())


def checked_settings(role):
    expected = ROOT / ENVIRONMENTS[role] / 'Scripts' / 'python.exe'
    if Path(sys.executable).resolve() != expected.resolve():
        raise ValueError(f'Use the original {role} environment for the replay.')
    manifest = verify()
    lock = read(LOCK)
    candidate = lock['methods']['layoutlmv3']
    expected_model = dict(manifest['methods']['layoutlmv3'], checkpoint=candidate['checkpoint'],
                          checkpoint_sha256=candidate['checkpoint_sha256'], training_updates=600)
    if lock['original_freeze_sha256'] != sha256_file(OUTPUT / 'manifest.json') or lock['methods'] != {
        'rules': manifest['methods']['rules'], 'layoutlmv3': expected_model,
    } or lock['selected_updates'] != 600:
        raise ValueError('The selected settings differ from the candidate lock or original experiment.')
    payload = ROOT / candidate['checkpoint']
    checkpoint, training = verified_checkpoint(private_run(payload.parent))
    evidence = lock['score_reports']['600']
    evidence_path = ROOT / evidence['source']
    if (payload.resolve() != checkpoint.resolve() or training['completed_steps'] != 600
            or training['checkpoint_sha256'] != candidate['checkpoint_sha256']
            or sha256_file(evidence_path) != evidence['sha256']
            or read(evidence_path)['checkpoint_sha256'] != candidate['checkpoint_sha256']):
        raise ValueError('The model checkpoint or development score changed.')
    return manifest, lock


def verify_attempts(path, ids):
    attempts = read(path / 'attempts.json')
    if [row['document_id'] for row in attempts] != ids:
        raise ValueError('Saved attempts do not cover the ordered workload.')
    for attempt in attempts:
        file = path / 'extractions' / f"{attempt['document_id']}.json"
        if sha256_file(file) != attempt['sha256']:
            raise ValueError('A saved extraction differs from its attempt log.')
    return attempts


def original_plan(original, manifest, smoke):
    original = original.resolve()
    if original.parent != RUN_ROOT.resolve():
        raise ValueError('Choose a completed original EVAL-02 run.')
    plan_path = original / 'plan.json'
    plan = read(plan_path)
    completion = read(original / 'inference-completed.json')
    if (completion['plan_sha256'] != sha256_file(plan_path)
            or plan['freeze_sha256'] != sha256_file(OUTPUT / 'manifest.json')
            or plan['run_id'] != original.name or plan['harness_sources'] != harness_hashes()
            or plan['mode'] != ('smoke' if smoke else 'reserved')
            or plan['ids'] != workload(manifest, smoke)
            or plan['methods'] != manifest['methods']):
        raise ValueError('The original run differs from the frozen EVAL-02 plan.')
    split = 'fitting_smoke' if smoke else PRIMARY
    return split, plan['ids'][split]


def plan_for(directory, original, manifest, lock, smoke):
    split, ids = original_plan(original, manifest, smoke)
    return {
        'run_id': directory.name, 'original': original.resolve().relative_to(ROOT).as_posix(),
        'mode': 'smoke' if smoke else 'retrospective',
        'freeze_sha256': lock['original_freeze_sha256'], 'candidate_sha256': sha256_file(LOCK),
        'runner_sha256': sha256_file(Path(__file__)),
        'ids': {split: ids}, 'warmup_order': manifest['warmup_order'],
        'resource_budget': manifest['resource_budget'], 'methods': lock['methods'],
    }


def infer(args):
    manifest, lock = checked_settings('inference')
    label = 'retrospective-smoke' if args.smoke else 'retrospective'
    directory = STUDY / f'{label}-{uuid4().hex}'
    plan = plan_for(directory, args.original_run, manifest, lock, args.smoke)
    split, ids = next(iter(plan['ids'].items()))
    source = args.original_run / split / '1' / 'rules'
    attempts = verify_attempts(source, ids)

    directory.mkdir(parents=True)
    write_json(directory / 'plan.json', plan)
    rules = directory / split / '1' / 'rules'
    (rules / 'extractions').mkdir(parents=True)
    for attempt in attempts:
        name = f"{attempt['document_id']}.json"
        copyfile(source / 'extractions' / name, rules / 'extractions' / name)
    copyfile(source / 'attempts.json', rules / 'attempts.json')
    print(f'Private retrospective run: {directory.relative_to(ROOT)}', flush=True)
    evaluate_worker(plan, split, 1, 'layoutlmv3', directory / split / '1' / 'layoutlmv3')
    write_json(directory / 'inference-completed.json', {'plan_sha256': sha256_file(directory / 'plan.json')})


def score(args):
    from research.evaluation.analyze_eval03 import checked_pairs, paired_interval
    from research.evaluation.score_eval02 import score_split

    manifest, lock = checked_settings('scoring')
    directory = args.run_dir.resolve()
    if directory.parent != STUDY.resolve() or not directory.name.startswith('retrospective-'):
        raise ValueError('Choose a private retrospective run.')
    plan_path = directory / 'plan.json'
    plan = read(plan_path)
    original = ROOT / plan['original']
    smoke = plan['mode'] == 'smoke'
    if (read(directory / 'inference-completed.json')['plan_sha256'] != sha256_file(plan_path)
            or plan != plan_for(directory, original, manifest, lock, smoke)):
        raise ValueError('The inference inputs differ from the recorded retrospective plan.')
    split, ids = next(iter(plan['ids'].items()))
    original_rules = verify_attempts(original / split / '1' / 'rules', ids)
    current_rules = verify_attempts(directory / split / '1' / 'rules', ids)
    model_attempts = verify_attempts(directory / split / '1' / 'layoutlmv3', ids)
    if original_rules != current_rules:
        raise ValueError('The saved rules results differ from EVAL-02.')

    output = directory / 'scoring'
    if output.exists():
        raise ValueError('This retrospective run already has a score.')
    with TemporaryDirectory(dir=directory) as temporary:
        staged = Path(temporary) / 'scoring'
        report = score_split(directory, plan, {'methods': plan['methods']}, split, staged)
        scores = {method: read(staged / split / method / 'counts_by_document.json')['LIR']
                  for method in ('rules', 'layoutlmv3')}
        prior = {method: read(original / 'scoring' / split / method / 'counts_by_document.json')['LIR']
                 for method in ('rules', 'layoutlmv3')}
        if prior['rules'] != scores['rules']:
            raise ValueError('Replayed baseline counts differ from the original scores.')
        intervals = {}
        if not smoke:
            settings = manifest['scoring']['bootstrap']
            intervals = {
                'versus_rules': paired_interval(checked_pairs(prior['rules'], scores['layoutlmv3']), settings),
                'versus_300_updates': paired_interval(checked_pairs(prior['layoutlmv3'], scores['layoutlmv3']), settings),
            }
        result = {'mode': plan['mode'], 'checkpoint_updates': 600, 'split': split, **report,
                  'paired_lir_intervals': intervals,
                  'candidate_completed': sum(row['status'] == 'completed' for row in model_attempts)}
        write_json(staged / 'summary.json', result)
        staged.rename(output)

    print(f'Private score: {(output / "summary.json").relative_to(ROOT)}')
    for method, tasks in report['methods'].items():
        lir = tasks['LIR']
        if lir['f1'] is not None:
            print(f"{method}: {lir['f1']:.2%} F1, {lir['precision']:.2%} precision, {lir['recall']:.2%} recall"
                  f" over {lir['documents']} eligible invoices")
    for name, stats in intervals.items():
        low, high = stats['interval_percentage_points']
        print(f"{name}: {stats['observed_percentage_points']:+.2f} pp, 95% interval [{low:+.2f}, {high:+.2f}] pp")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)
    prediction = commands.add_parser('infer')
    prediction.add_argument('--original-run', type=Path, default=RUN_ROOT / 'reserved-v1')
    prediction.add_argument('--smoke', action='store_true')
    prediction.set_defaults(action=infer)
    scoring = commands.add_parser('score')
    scoring.add_argument('--run-dir', type=Path, required=True)
    scoring.set_defaults(action=score)
    args = parser.parse_args()
    try:
        args.action(args)
    except (OSError, ValueError) as error:
        parser.exit(1, f'{error}\n')


if __name__ == '__main__':
    main()
