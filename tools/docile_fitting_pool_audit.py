"""Check fitting-page selection scores against frozen model predictions after row grouping."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
import json
from pathlib import Path
from random import Random

from research.data.prepare_docile_pilot import write_json
from research.model.train_invoice_model import ARCHIVE, SEED, sha256_file
from tools.docile_organizer_finetune import DESCRIPTION, fitting_order
from tools.docile_organizer_reproduction import (
    CHECKPOINT, organizer_source, poppler_directory, run_organizer_inference,
)


def sample_pages(pool, zero_pages, positive_pages):
    zero = [page for page in pool if page['hardness'] == 0]
    positive = sorted((page for page in pool if page['hardness'] > 0), key=lambda page: -page['hardness'])
    return Random(SEED).sample(zero, min(zero_pages, len(zero))) + positive[:positive_pages]


def load_audited_pages(plan, plan_hash, audit_paths):
    planned = {(page['document_id'], page['page']): page for page in plan['pool']}
    audited = {}
    for path in audit_paths:
        report = json.loads(path.read_bytes())
        if (report['plan_sha256'] != plan_hash or report['checkpoint_sha256'] != plan['baseline_sha256']
                or report['upstream_revision'] != plan['upstream_revision']):
            raise ValueError(f'Audit provenance does not match the fitting plan: {path}')
        for page in report['pages']:
            key = page['document_id'], page['page']
            if key not in planned or any(page.get(k) != value for k, value in planned[key].items()):
                raise ValueError(f'An audited page differs from the fitting plan: {key}')
            if key in audited and audited[key] != page:
                raise ValueError(f'Audits disagree about the same fitting page: {key}')
            audited[key] = page
    return audited


def page_metrics(document, records, page):
    from docile.dataset import Field
    from docile.evaluation.line_item_matching import get_lir_matches
    from docile.evaluation.pcc import get_document_pccs
    from docile.evaluation.pcc_field_matching import get_matches
    from tools.docile_description_diagnostics import ocr_evidence

    predictions = [Field.from_dict({key: value for key, value in field.items() if key != 'groups'})
                   for field in records]
    with document:
        pcc = get_document_pccs(document)
        gold = document.annotation.li_fields
        grouped, _ = get_lir_matches(predictions, gold, pcc)
        descriptions = grouped.filter(exclude_only_for_ap=True, fieldtype=DESCRIPTION)
        ungrouped = get_matches(descriptions.predictions, descriptions.annotations, pcc)
        recovered = {id(pair.gold) for pair in ungrouped.matches}
        missed = [field for field in descriptions.false_negatives if field.page == page]
        words = document.ocr.get_all_words(page=page, snapped=True)
        return {
            'description_matches': sum(pair.gold.page == page for pair in descriptions.matches),
            'description_false_negatives': len(missed),
            'description_false_positives': sum(field.page == page for field in descriptions.false_positives),
            'missed_descriptions_matched_without_rows': sum(id(field) in recovered for field in missed),
            'missed_descriptions_with_high_ocr_word_recall': sum(
                ocr_evidence(field, words)[0] == 'high_word_recall' for field in missed
            ),
        }


def audit(args):
    source, revision = organizer_source(args.upstream.resolve())
    poppler_path = poppler_directory(args.poppler_dir, args.upstream.resolve())

    from docile.dataset import CachingConfig, Dataset
    import torch

    plan = json.loads(args.plan.read_bytes())
    plan_hash = sha256_file(args.plan)
    checkpoint = args.baseline_run / CHECKPOINT
    digest = sha256_file(checkpoint / 'pytorch_model.bin')
    if plan['baseline_sha256'] != digest or plan['upstream_revision'] != revision:
        raise ValueError('Use the checkpoint and source revision that created the fitting plan.')
    pool = plan['pool']
    fitting_ids = set(fitting_order())
    if any(row['document_id'] not in fitting_ids for row in pool):
        raise ValueError('The plan contains pages outside the approved fitting split.')
    excluded = load_audited_pages(plan, plan_hash, args.exclude_audit)
    standard = set(plan['arms']['standard'])
    remaining = [
        row for index, row in enumerate(pool)
        if (row['document_id'], row['page']) not in excluded
        and (args.partition == 'all' or (index in standard) == (args.partition == 'standard'))
    ]
    sample = sample_pages(remaining, args.zero_pages, args.positive_pages)
    ids = sorted({row['document_id'] for row in sample})
    if not sample or len(ids) != len(sample):
        raise ValueError('Select at least one page and use a plan with one page per invoice.')
    image_cache = CachingConfig.MEMORY if len(ids) <= 20 else CachingConfig.OFF
    dataset = Dataset('fitting-audit', ARCHIVE, docids=ids, load_annotations=False,
                      load_ocr=False, cache_images=image_cache)
    args.output.mkdir(parents=True)
    torch.set_num_threads(4)
    run_organizer_inference(source, dataset, checkpoint, args.output, poppler_path, split='fitting-audit')

    predictions = json.loads((args.output / 'fitting-audit_predictions_LIR.json').read_bytes())
    if predictions.keys() != set(ids):
        raise ValueError('Inference did not cover the fitting sample.')
    totals = defaultdict(Counter)
    pages = []
    for row in sample:
        counts = page_metrics(dataset[row['document_id']], predictions[row['document_id']], row['page'])
        kind = 'zero_selection_score' if row['hardness'] == 0 else 'positive_selection_score'
        totals[kind].update(counts)
        totals[kind]['pages'] += 1
        totals[kind]['pages_with_any_description_error'] += bool(
            counts['description_false_negatives'] or counts['description_false_positives']
        )
        pages.append({**row, **counts})
    report = {'scope': 'project fitting pages, scored after organizer word selection and row grouping',
              'plan_sha256': plan_hash, 'checkpoint_sha256': digest,
              'upstream_revision': revision, 'sample_seed': SEED, 'partition': args.partition,
              'groups': totals, 'pages': pages}
    target = args.output / 'fitting-pool-audit.json'
    write_json(target, report)
    print(json.dumps(totals, indent=2))
    print(f'Fitting pool audit: {target}')


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--upstream', type=Path, required=True)
    parser.add_argument('--baseline-run', type=Path, required=True)
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--zero-pages', type=int, default=8)
    parser.add_argument('--positive-pages', type=int, default=2)
    parser.add_argument('--partition', choices=('all', 'standard', 'reserve'), default='all',
                        help='Audit the standard arm, the reserve pool, or both.')
    parser.add_argument('--exclude-audit', type=Path, action='append', default=[],
                        help='Skip pages already covered by this audit. Repeat for multiple reports.')
    parser.add_argument('--poppler-dir', type=Path)
    args = parser.parse_args()
    if min(args.zero_pages, args.positive_pages) < 0:
        parser.error('Sample sizes cannot be negative.')
    audit(args)
