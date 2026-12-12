"""Compare a description-cell candidate with a saved MODEL-04 tuning run."""
import argparse
from collections import Counter
from itertools import combinations
import json
from pathlib import Path
from zipfile import ZipFile

from docile.dataset import CachingConfig, Dataset, Field
from docile.evaluation.pcc import get_document_pccs
from docile.evaluation.pcc_field_matching import get_matches

from contracts.docile_adapter import to_docile
from contracts.validate import validate_extraction
from research.baseline.run_invoice_baseline import tuning_ids
from research.data.invoice_labels import DESCRIPTION
from research.data.shared_ocr import PREPARATION, decode_ocr
from research.evaluation.prediction_policy import evaluation_view
from research.evaluation.score_development import DevelopmentScorer, metrics_with_support
from research.evaluation.tune_cutoffs import checked_run
from research.model.description_cells import join_description_cells
from research.model.predict_windowed import RECONCILED_CONFIGURATION
from research.model.train_invoice_model import ARCHIVE, verify_archive


def repeated_pairs(predictions):
    by_value = {}
    for row in predictions['line_items']:
        for field in row['fields']:
            if field['fieldtype'] == DESCRIPTION:
                key = ' '.join(field['text'].casefold().split())
                by_value.setdefault(key, []).append((row['line_item_id'], field['field_id']))
    return {
        tuple(sorted((left, right))) for occurrences in by_value.values()
        for (row_a, left), (row_b, right) in combinations(occurrences, 2) if row_a != row_b
    }


def description_matches(record, docid, gold, pcc):
    predictions = [
        Field.from_dict(field) for field in to_docile(record, 'LIR')[docid]
        if field['fieldtype'] == DESCRIPTION
    ]
    return get_matches(predictions, gold, pcc, iou_threshold=1.0)


def matched_gold(matching):
    return {pair.gold for pair in matching.matches}


def check(run, lir_cutoff, boundary_replay=None):
    summary = json.loads((run / 'summary.json').read_bytes())
    ids = summary['source_document_ids']
    if (
        summary['split'] != 'tuning' or summary['configuration_id'] != RECONCILED_CONFIGURATION
        or summary['archive_sha256'] != verify_archive()
        or summary['overlap_tokens'] != 64 or summary['max_model_tokens'] != 512
    ):
        raise ValueError('Expected a reconciled MODEL-04 tuning run with 64-token overlap.')
    if boundary_replay is not None and not set(boundary_replay) <= set(ids):
        raise ValueError('Boundary replay invoices must be in the selected tuning run.')
    scorers = {name: DevelopmentScorer() for name in ('baseline', 'candidate')}
    localization = {name: {} for name in scorers}
    counts = Counter(dict.fromkeys((
        'joins', 'changed_documents', 'repeated_pairs_baseline', 'repeated_pairs_lost',
        'localization_gold_gained', 'localization_gold_lost', 'lir_description_gold_gained',
        'lir_description_gold_lost', 'boundary_cases', 'boundary_localized_baseline',
        'boundary_localized_candidate', 'boundary_lir_baseline', 'boundary_lir_candidate',
    ), 0))
    with ZipFile(ARCHIVE) as archive:
        if not ids or len(ids) != len(set(ids)) or not set(ids) <= set(tuning_ids(PREPARATION, archive)):
            raise ValueError('All invoices must belong to the tuning split.')
        docs = Dataset(
            'description-cell-check', ARCHIVE, docids=sorted(ids), load_annotations=False,
            load_ocr=False, cache_images=CachingConfig.OFF,
        )
        for doc in docs:
            docid = doc.docid
            baseline = validate_extraction(json.loads((run / 'extractions' / f'{docid}.json').read_bytes()))
            ocr = decode_ocr(archive.read(f'ocr/{docid}.json'))
            method = baseline['method']
            if (
                method['name'] != 'layoutlmv3' or method['configuration_id'] != RECONCILED_CONFIGURATION
                or method['model_revision'] != f"sha256:{summary['checkpoint_sha256']}"
                or method['ocr']['input_sha256'] != ocr.input_sha256
            ):
                raise ValueError('Extraction provenance differs from the run or cached OCR.')
            original = baseline['predictions']
            patched, joins = join_description_cells(original, ocr)
            candidate = validate_extraction({**baseline, 'predictions': patched})
            counts['joins'] += len(joins)
            counts['changed_documents'] += bool(joins)
            repeats = repeated_pairs(original)
            counts['repeated_pairs_baseline'] += len(repeats)
            counts['repeated_pairs_lost'] += len(repeats - repeated_pairs(patched))
            with doc:
                line_items = doc.annotation.li_fields
                gold = [field for field in line_items if field.fieldtype == DESCRIPTION]
                pcc = get_document_pccs(doc)
            boundary_gold = set()
            if boundary_replay and docid in boundary_replay:
                boundary_gold = {
                    line_items[case['gold_index']] for case in boundary_replay[docid]['64']['cases']
                }
                if not boundary_gold <= set(gold):
                    raise ValueError('Boundary cases must refer to annotated descriptions.')
            counts['boundary_cases'] += len(boundary_gold)

            matched = {}
            row_matched = {}
            for name, record in (('baseline', baseline), ('candidate', candidate)):
                scored = evaluation_view(record, 0, lir_cutoff)
                scorers[name].add(scored, doc)
                localization[name][docid] = description_matches(scored, docid, gold, pcc)
                matched[name] = matched_gold(localization[name][docid])
                lir = scorers[name].matchings['LIR'].get(docid)
                row_matched[name] = {field for field in matched_gold(lir) if field.fieldtype == DESCRIPTION} if lir else set()
                counts[f'boundary_localized_{name}'] += len(boundary_gold & matched[name])
                counts[f'boundary_lir_{name}'] += len(boundary_gold & row_matched[name])
            counts['localization_gold_gained'] += len(matched['candidate'] - matched['baseline'])
            counts['localization_gold_lost'] += len(matched['baseline'] - matched['candidate'])
            counts['lir_description_gold_gained'] += len(row_matched['candidate'] - row_matched['baseline'])
            counts['lir_description_gold_lost'] += len(row_matched['baseline'] - row_matched['candidate'])

    report = {'documents': len(ids), 'lir_cutoff': lir_cutoff, 'counts': dict(counts)}
    for name, scorer in scorers.items():
        scores, _, _ = scorer.report()
        report[name] = {
            'description_localization': metrics_with_support(localization[name]),
            'description_lir': scores['tasks']['LIR']['by_field'][DESCRIPTION],
            'description_lir_text': scores['tasks']['LIR']['text_values'][DESCRIPTION],
            'lir': scores['tasks']['LIR']['metrics'],
        }
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--window-run', type=Path, required=True)
    parser.add_argument('--lir-cutoff', type=float, default=0.0)
    parser.add_argument('--boundary-replay', type=Path)
    args = parser.parse_args()
    replay = json.loads(args.boundary_replay.read_bytes()) if args.boundary_replay else None
    print(json.dumps(check(checked_run(args.window_run, 'model04'), args.lir_cutoff, replay), indent=2))


if __name__ == '__main__':
    main()
