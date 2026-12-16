"""Rank audited reserve pages by final description errors and check replacement capacity."""
from argparse import ArgumentParser
from fractions import Fraction
import json
from pathlib import Path

from research.data.prepare_docile_pilot import write_json
from research.model.train_invoice_model import sha256_file
from tools.docile_fitting_pool_audit import load_audited_pages


def error_total(page):
    return page['description_false_negatives'] + page['description_false_positives']


def error_fraction(page):
    errors = error_total(page)
    return Fraction(errors, errors + page['description_matches']) if errors else Fraction(0)


def summarize(pool, audited):
    eligible = [page for page in audited if error_total(page)]
    return {
        'pool_pages': len(pool),
        'audited_pages': len(audited),
        'pages_with_final_description_errors': len(eligible),
        'missed_descriptions': sum(page['description_false_negatives'] for page in audited),
        'false_description_predictions': sum(page['description_false_positives'] for page in audited),
        'misses_with_high_ocr_word_recall': sum(page['missed_descriptions_with_high_ocr_word_recall']
                                                for page in audited),
    }


def rank(plan_path, audits, output):
    if output.exists():
        raise ValueError('Choose a new ranking report path.')
    plan = json.loads(plan_path.read_bytes())
    plan_hash = sha256_file(plan_path)
    audited = load_audited_pages(plan, plan_hash, audits)
    standard = set(plan['arms']['standard'])
    targeted = set(plan['arms']['targeted'])
    kept = standard & targeted
    replaced = standard - targeted
    replacement_count = len(targeted - standard)
    pool = plan['pool']
    if len({page['document_id'] for page in pool}) != len(pool):
        raise ValueError('Replacement capacity requires a fitting plan with one page per invoice.')
    partitions = {
        'kept_standard': [page for index, page in enumerate(pool) if index in kept],
        'standard_replacements': [page for index, page in enumerate(pool) if index in replaced],
        'reserve': [pool[index] for index in range(len(pool)) if index not in standard],
    }
    assessed = {
        name: [audited[(row['document_id'], row['page'])] for row in pages
               if (row['document_id'], row['page']) in audited]
        for name, pages in partitions.items()
    }
    summary = {name: summarize(pages, assessed[name]) for name, pages in partitions.items()}
    ranked = sorted(
        (page for page in assessed['reserve'] if error_total(page)),
        key=lambda page: (-error_fraction(page), -page['missed_descriptions_with_high_ocr_word_recall'],
                          -error_total(page), page['document_id']),
    )
    reserve_unaudited = len(partitions['reserve']) - len(assessed['reserve'])
    report = {
        'scope': 'audited fitting pages, ranked by final description errors',
        'plan_sha256': plan_hash,
        'partitions': summary,
        'replacement_pages_required': replacement_count,
        'confirmed_replacement_pages': len(ranked),
        'reserve_pages_still_unaudited': reserve_unaudited,
        'enough_replacements_confirmed': len(ranked) >= replacement_count,
        'most_possible_replacements_after_remaining_audit': len(ranked) + reserve_unaudited,
        'ranked_reserve_pages': [{**row, 'description_error_fraction': float(error_fraction(row))}
                                 for row in ranked],
    }
    write_json(output, report)
    print(json.dumps({key: value for key, value in report.items() if key != 'ranked_reserve_pages'}, indent=2))
    print(f'Fitting-page ranking: {output}')


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--audit', type=Path, action='append', required=True, help='Repeat for each completed audit.')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    rank(args.plan, args.audit, args.output)
