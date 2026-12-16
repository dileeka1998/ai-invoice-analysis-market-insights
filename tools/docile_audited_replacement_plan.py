"""Make a matched fitting plan using errors measured after organizer row grouping."""
from argparse import ArgumentParser
import json
from pathlib import Path

from research.data.prepare_docile_pilot import write_json
from research.model.train_invoice_model import sha256_file
from tools.docile_fitting_pool_audit import load_audited_pages
from tools.docile_fitting_pool_rank import error_fraction, error_total


SELECTION = 'audited_description_replacements'


def annotated_count(page):
    return page['description_matches'] + page['description_false_negatives']


def replacement_arms(plan):
    """Reconstruct the two sequences so training can verify the planned swaps."""
    standard = list(range(plan['steps']))
    targeted = standard.copy()
    seen_steps, seen_reserve = set(), set()
    for pair in plan['replacements']:
        step = pair['standard_index']
        replacement = pair['reserve_index']
        if (not 0 <= step < len(standard) or not len(standard) <= replacement < len(plan['pool'])
                or step in seen_steps or replacement in seen_reserve):
            raise ValueError('Replacements must pair distinct standard steps with distinct reserve pages.')
        if (error_total(pair['standard_metrics']) or not error_total(pair['reserve_metrics'])
                or any(pair['standard_metrics'].get(k) != v for k, v in plan['pool'][step].items())
                or any(pair['reserve_metrics'].get(k) != v for k, v in plan['pool'][replacement].items())):
            raise ValueError('A replacement differs from the audited control or error-bearing reserve page.')
        seen_steps.add(step)
        seen_reserve.add(replacement)
        targeted[step] = replacement
    if not seen_steps:
        raise ValueError('The matched plan must replace at least one fitting page.')
    return {'standard': standard, 'targeted': targeted}


def match_pages(plan, audited, count):
    from scipy.optimize import linear_sum_assignment

    clean = []
    errors = []
    standard = set(plan['arms']['standard'])
    for index, row in enumerate(plan['pool']):
        page = audited.get((row['document_id'], row['page']))
        if page is None:
            continue
        if index in standard and not error_total(page):
            clean.append((index, page))
        if index not in standard and error_total(page):
            errors.append((index, page))
    errors.sort(key=lambda item: (-error_fraction(item[1]), -item[1]['missed_descriptions_with_high_ocr_word_recall'],
                                  -error_total(item[1]), item[1]['document_id']))
    if len(clean) < count or len(errors) < count:
        raise ValueError(f'Need {count} audited pages on each side; found {len(clean)} clean controls '
                         f'and {len(errors)} reserve pages with errors.')
    chosen = errors[:count]
    costs = [[abs(annotated_count(error) - annotated_count(control)) for _, control in clean]
             for _, error in chosen]
    rows, columns = linear_sum_assignment(costs)
    pairs = []
    for i, j in zip(rows, columns, strict=True):
        control_index, control = clean[j]
        reserve_index, error = chosen[i]
        pairs.append({
            'standard_index': control_index, 'reserve_index': reserve_index,
            'standard_metrics': control, 'reserve_metrics': error,
            'annotated_description_count_difference': costs[i][j],
        })
    return sorted(pairs, key=lambda pair: pair['standard_index'])


def make_plan(args):
    from tools.docile_full_label_trial import LEARNING_RATE, WEIGHT_DECAY

    original = json.loads(args.original_plan.read_bytes())
    plan_hash = sha256_file(args.original_plan)
    training_path = args.standard_run / 'training.json'
    training = json.loads(training_path.read_bytes())
    scorer = json.loads((args.standard_run / 'validation-full' / 'comparison.json').read_bytes())
    expected = [original['pool'][i] for i in original['arms']['standard']]
    keys = ('document_id', 'page')
    if (original['arms']['standard'] != list(range(original['steps']))
            or len({row['document_id'] for row in original['pool']}) != len(original['pool'])
            or training['arm'] != 'standard' or training['plan_sha256'] != plan_hash
            or training['baseline_sha256'] != original['baseline_sha256']
            or training['upstream_revision'] != original['upstream_revision']
            or training['learning_rate'] != LEARNING_RATE or training['weight_decay'] != WEIGHT_DECAY
            or scorer['checkpoint_sha256'] != training['checkpoint_sha256'] or scorer['documents'] != 500
            or [tuple(row[k] for k in keys) for row in expected]
            != [tuple(row[k] for k in keys) for row in training['updates']]):
        raise ValueError('The completed standard run differs from the original matched protocol.')
    audited = load_audited_pages(original, plan_hash, args.audit)
    pairs = match_pages(original, audited, args.replacements)
    outcome = {
        **original,
        'selection_rule': SELECTION,
        'original_plan_sha256': plan_hash,
        'audit_sha256': [sha256_file(path) for path in args.audit],
        'standard_training_sha256': sha256_file(training_path),
        'replacements': pairs,
        'matched_sample': {
            'shared_updates': original['steps'] - len(pairs),
            'replaced_updates': len(pairs),
            'standard_annotated_descriptions': sum(annotated_count(pair['standard_metrics']) for pair in pairs),
            'targeted_annotated_descriptions': sum(annotated_count(pair['reserve_metrics']) for pair in pairs),
            'exact_description_count_pairs': sum(pair['annotated_description_count_difference'] == 0
                                                  for pair in pairs),
            'targeted_missed_descriptions': sum(pair['reserve_metrics']['description_false_negatives']
                                               for pair in pairs),
            'targeted_false_description_predictions': sum(pair['reserve_metrics']['description_false_positives']
                                                          for pair in pairs),
        },
    }
    outcome['arms'] = replacement_arms(outcome)
    write_json(args.output, outcome)
    print(json.dumps(outcome['matched_sample'], indent=2))
    print(f'Audited replacement plan: {args.output}')


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--original-plan', type=Path, required=True)
    parser.add_argument('--standard-run', type=Path, required=True)
    parser.add_argument('--audit', type=Path, action='append', required=True)
    parser.add_argument('--replacements', type=int, default=20)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.replacements < 1 or args.output.exists():
        parser.error('Choose a positive replacement count and a new output path.')
    make_plan(args)
