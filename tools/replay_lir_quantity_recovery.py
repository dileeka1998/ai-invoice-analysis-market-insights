"""Check the quantity-only reconstruction rule on archived EVAL-02 unseen-layout predictions."""
import argparse
from pathlib import Path
from time import monotonic
from zipfile import ZipFile

from research.data.invoice_labels import QUANTITY
from research.data.prepare_docile_pilot import ROOT, write_json
from research.model.train_invoice_model import ARCHIVE, sha256_file
from tools.audit_layoutlmv3_lir import STUDY, read, saved_tuning_run
from tools.evaluate_lir_cell_reconstruction import BASELINE, evaluate, quality
from tools.layoutlmv3_retrospective import LOCK, PRIMARY, verify_attempts


POLICY = 'quantity_only'
MINIMUM_ANCHORS = 1


def checked_cohort(run_dir):
    if run_dir.parent != STUDY.resolve():
        raise ValueError('Choose an archived retrospective run in the checkpoint study directory.')
    plan_path = run_dir / 'plan.json'
    plan = read(plan_path)
    lock = read(LOCK)
    original = read(ROOT / plan['original'] / 'plan.json')
    _, _, _, tuning_ids = saved_tuning_run()
    if (plan['mode'] != 'retrospective' or plan['run_id'] != run_dir.name or set(plan['ids']) != {PRIMARY}
            or plan['candidate_sha256'] != sha256_file(LOCK) or plan['methods'] != lock['methods']
            or lock['selected_updates'] != 600 or plan['methods']['layoutlmv3']['cutoffs']['LIR'] != 0
            or plan['ids'][PRIMARY] != original['ids'][PRIMARY] or original['mode'] != 'reserved'
            or plan['freeze_sha256'] != original['freeze_sha256']
            or read(run_dir / 'inference-completed.json')['plan_sha256'] != sha256_file(plan_path)):
        raise ValueError('The archived run differs from the original unseen-layout workload or selected model.')
    ids = plan['ids'][PRIMARY]
    if len(set(ids)) != len(ids) or set(ids).intersection(tuning_ids):
        raise ValueError('The replay needs distinct invoices outside the development tuning cohort.')
    predictions = run_dir / PRIMARY / '1' / 'layoutlmv3'
    if any(attempt['status'] != 'completed' for attempt in verify_attempts(predictions, ids)):
        raise ValueError('The unseen-layout replay requires completed saved predictions for every invoice.')
    counts_path = run_dir / 'scoring' / PRIMARY / 'layoutlmv3' / 'counts_by_document.json'
    return ids, predictions, counts_path


def run(run_dir, seconds):
    deadline = monotonic() + seconds if seconds else float('inf')
    ids, predictions, counts_path = checked_cohort(run_dir)
    rules_predictions = predictions.with_name('rules')
    rules_counts_path = counts_path.parent.with_name('rules') / counts_path.name
    if any(attempt['status'] != 'completed' for attempt in verify_attempts(rules_predictions, ids)):
        raise ValueError('The rules comparison requires completed archived predictions for every invoice.')
    with ZipFile(ARCHIVE) as archive:
        scores, additions, missed = evaluate(
            predictions, ids, archive, deadline, targets=(QUANTITY,), min_anchors={POLICY: MINIMUM_ANCHORS},
            expected_by_document=read(counts_path)['LIR'],
        )
        rules_scores, rules_additions, _ = evaluate(
            rules_predictions, ids, archive, deadline, targets=(QUANTITY,), min_anchors={POLICY: MINIMUM_ANCHORS},
            expected_by_document=read(rules_counts_path)['LIR'],
        )
    correct, incorrect = quality(additions[POLICY])
    baseline, candidate = scores[BASELINE], scores[POLICY]
    passes = (correct > 0 and incorrect == 0 and candidate['exact_values'] > baseline['exact_values']
              and candidate['exact_rows'] >= baseline['exact_rows'])
    output = run_dir / 'quantity-recovery.json'
    write_json(output, {
        'analysis': 'retrospective', 'split': PRIMARY, 'source_invoices': len(ids),
        'policy': {'target': QUANTITY, 'minimum_anchors': MINIMUM_ANCHORS},
        'baseline_counts_sha256': sha256_file(counts_path),
        'plan_sha256': sha256_file(run_dir / 'plan.json'),
        'implementation_sha256': {path: sha256_file(ROOT / path) for path in (
            'tools/replay_lir_quantity_recovery.py', 'tools/evaluate_lir_cell_reconstruction.py',
            'research/baseline/line_item_rules.py',
        )},
        'scores': scores, 'additions': additions[POLICY], 'ocr_evidenced_misses': missed,
        'passes_suggestion_trial_gate': passes,
        'archived_rules_comparison': {'scores': rules_scores, 'additions': rules_additions[POLICY],
                                      'baseline_counts_sha256': sha256_file(rules_counts_path)},
    })
    print(f"{len(ids)} saved invoices, {baseline['eligible_invoices']} eligible for LIR.")
    for name, row in scores.items():
        print(f"{name}: {row['f1']:.2%} F1, {row['exact_values']} exact values, {row['exact_rows']} exact rows.")
    print(f'Correct quantity additions: {correct}; incorrect quantity additions: {incorrect}.')
    print(f'Passes suggestion trial gate: {passes}.')
    rules_correct, rules_incorrect = quality(rules_additions[POLICY])
    print(f'Archived rules output: {rules_correct} correct quantity additions, {rules_incorrect} incorrect.')
    print(f'Private quantity report: {output.relative_to(ROOT)}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-dir', type=Path, required=True, help='Completed 600-update retrospective run.')
    parser.add_argument('--seconds', type=int, default=240, help='Runtime limit in seconds. Use 0 for no limit.')
    args = parser.parse_args()
    if args.seconds < 0:
        parser.error('--seconds must be nonnegative')
    try:
        run(args.run_dir.resolve(), args.seconds)
    except (OSError, ValueError, TimeoutError) as error:
        parser.exit(1, f'{error}\n')
