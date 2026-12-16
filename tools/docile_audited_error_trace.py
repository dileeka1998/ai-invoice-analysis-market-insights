"""Trace final description misses on the audited replacement fitting pages."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
import json
from pathlib import Path

from research.data.prepare_docile_pilot import write_json
from research.model.train_invoice_model import ARCHIVE, sha256_file
from tools.docile_audited_replacement_plan import SELECTION, replacement_arms
from tools.docile_description_diagnostics import box_evidence, ocr_evidence
from tools.docile_description_tag_trace import raw_observer, trace_cases
from tools.docile_fitting_pool_audit import load_audited_pages
from tools.docile_organizer_finetune import DESCRIPTION, fitting_order
from tools.docile_organizer_reproduction import (
    CHECKPOINT, organizer_source, poppler_directory, run_organizer_inference, signatures,
)


def missed_cases(dataset, rows, repeated):
    from docile.dataset import Field
    from docile.evaluation.line_item_matching import get_lir_matches
    from docile.evaluation.pcc import get_document_pccs
    from docile.evaluation.pcc_field_matching import get_matches

    cases = []
    coverage = Counter()
    for document in dataset:
        row = rows[document.docid]
        page = row['page']
        predictions = [Field.from_dict({k: v for k, v in field.items() if k != 'groups'})
                       for field in repeated[document.docid]]
        with document:
            pcc = get_document_pccs(document)
            matching, _ = get_lir_matches(predictions, document.annotation.li_fields, pcc)
            descriptions = matching.filter(exclude_only_for_ap=True, fieldtype=DESCRIPTION)
            missed = [gold for gold in descriptions.false_negatives if gold.page == page]
            false_positives = sum(pred.page == page for pred in descriptions.false_positives)
            if (len(missed) != row['description_false_negatives']
                    or false_positives != row['description_false_positives']):
                raise ValueError('Traced final description counts differ from the fitting audit.')
            coverage['missed_descriptions'] += len(missed)
            coverage['false_description_predictions'] += false_positives
            exact = get_matches(descriptions.predictions, descriptions.annotations, pcc)
            row_free = {id(pair.gold) for pair in exact.matches}
            candidates = [(pred, pcc.get_covered_pccs(pred.bbox, page))
                          for pred in descriptions.predictions if pred.page == page]
            words = document.ocr.get_all_words(page=page, snapped=True)
            for field in missed:
                quality, recall, ocr_text = ocr_evidence(field, words)
                coverage[quality] += 1
                if quality == 'high_word_recall':
                    geometry, _, _, _, _ = box_evidence(
                        pcc.get_covered_pccs(field.bbox, page), candidates, id(field) in row_free
                    )
                    cases.append({'document_id': document.docid, 'page': page + 1,
                                  'gold_row': field.line_item_id, 'gold_bbox': field.bbox.to_tuple(),
                                  'gold_text': field.text, 'ocr_text': ocr_text,
                                  'ocr_word_recall': recall, 'geometry': geometry})
    return cases, coverage


def competition_counts(traces):
    counts = Counter()
    for case in traces:
        lost = [word for word in case['words'] if word['raw_positive'] and not word['chosen_for_description']]
        competing = [word for word in lost if word['competing_score'] >= max(word['begin_score'], word['inside_score'])]
        counts['misses_with_any_description_word_lost_in_selection'] += bool(lost)
        counts['misses_with_any_competing_label_at_least_as_strong'] += bool(competing)
        counts['description_words_with_competing_label_at_least_as_strong'] += len(competing)
    return counts


def run(args):
    upstream = args.upstream.resolve()
    source, revision = organizer_source(upstream)
    poppler = poppler_directory(args.poppler_dir, upstream)

    from docile.dataset import CachingConfig, Dataset
    import torch

    plan = json.loads(args.plan.read_bytes())
    if plan.get('selection_rule') != SELECTION or replacement_arms(plan) != plan['arms']:
        raise ValueError('Use the audited replacement plan.')
    if {sha256_file(path) for path in args.audit} != set(plan['audit_sha256']):
        raise ValueError('Use the audit reports that created the replacement plan.')
    audited = load_audited_pages(plan, plan['original_plan_sha256'], args.audit)
    rows = {pair['reserve_metrics']['document_id']: pair['reserve_metrics'] for pair in plan['replacements']}
    if not rows.keys() <= set(fitting_order()) or any(audited[(docid, row['page'])] != row for docid, row in rows.items()):
        raise ValueError('The replaced pages must match the audit and belong to the fitting split.')
    reference = {}
    for path in args.audit:
        predictions = json.loads((path.parent / 'fitting-audit_predictions_LIR.json').read_bytes())
        reference.update({docid: fields for docid, fields in predictions.items() if docid in rows})
    if reference.keys() != rows.keys():
        raise ValueError('Saved audit predictions do not cover the replacement pages.')
    checkpoint = args.baseline_run / CHECKPOINT
    if revision != plan['upstream_revision'] or sha256_file(checkpoint / 'pytorch_model.bin') != plan['baseline_sha256']:
        raise ValueError('Use the upstream revision and frozen checkpoint used by the audit.')
    dataset = Dataset('audited-replacement-trace', ARCHIVE, docids=sorted(rows), load_annotations=False,
                      load_ocr=False, cache_images=CachingConfig.MEMORY)
    args.output.mkdir(parents=True)
    raw = defaultdict(dict)
    torch.set_num_threads(4)
    split = 'fitting-trace'
    run_organizer_inference(
        source, dataset, checkpoint, args.output, poppler,
        trace=raw_observer(raw, include_competitors=True), split=split,
    )
    repeated = json.loads((args.output / f'{split}_predictions_LIR.json').read_bytes())
    if repeated.keys() != rows.keys() or any(signatures(fields) != signatures(reference[key])
                                               for key, fields in repeated.items()):
        raise ValueError('Traced inference differs from the saved fitting predictions.')
    cases, coverage = missed_cases(dataset, rows, repeated)
    intermediate = json.loads((args.output / f'{split}_intermediate_predictions.json').read_bytes())
    traces, by_geometry = trace_cases(cases, raw, intermediate)
    summary = {
        'scope': 'fitting replacements, detailed trace of final misses with high OCR word recall',
        'fitting_pages': len(rows), 'plan_sha256': sha256_file(args.plan),
        'checkpoint_sha256': plan['baseline_sha256'], 'coverage': coverage,
        'outcomes': Counter(row['outcome'] for row in traces),
        'competition': competition_counts(traces),
        'outcomes_by_final_geometry': by_geometry,
    }
    target = args.output / 'audited-error-trace.json'
    write_json(target, {**summary, 'traced_misses': traces})
    print(json.dumps(summary, indent=2))
    print(f'Audited fitting error trace: {target}')


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--upstream', type=Path, required=True)
    parser.add_argument('--baseline-run', type=Path, required=True)
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--audit', type=Path, action='append', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--poppler-dir', type=Path)
    run(parser.parse_args())
