"""Compare the synthetic checkpoint and organizer on annotated DocILE validation."""
from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from research.data.audit_docile_splits import read_ids
from research.data.invoice_labels import LINE_ITEM_LABELS
from research.data.prepare_docile_pilot import ROOT, write_json
from research.model.train_invoice_model import ARCHIVE, sha256_file
from tools.download_docile_pretraining import ARCHIVES, DESTINATION


PLAN = ROOT / '.local-runs/docile-pretraining-official/matched-300-plan.json'
LABELS = frozenset(LINE_ITEM_LABELS)


def validation_ids(archive):
    ids = sorted(read_ids(archive.read('val.json'), 'DocILE validation'))
    if len(ids) != 500:
        raise ValueError('Expected the 500 annotated DocILE validation invoices.')
    return ids


def infer(args):
    from research.model.layoutlmv3_windows import DEFAULT_OVERLAP
    from research.model.train_invoice_model import private_run, verified_checkpoint
    from tools.docile_blind_export import export_method

    selected = json.loads(PLAN.read_bytes())['arms']['synthetic']
    run_dir = private_run(ROOT / selected['checkpoint_directory'])
    checkpoint, training = verified_checkpoint(run_dir)
    if training['checkpoint_sha256'] != selected['checkpoint_sha256']:
        raise ValueError('Checkpoint differs from the frozen synthetic arm.')
    settings = {
        'checkpoint': checkpoint.relative_to(ROOT).as_posix(), 'checkpoint_sha256': selected['checkpoint_sha256'],
        'revision': 'synthetic-validation-row-study-v1', 'overlap': DEFAULT_OVERLAP,
        'cutoffs': {'KILE': .8, 'LIR': 0.0},
    }
    if args.output.exists():
        raise ValueError('Choose a new prediction directory.')
    with ZipFile(ARCHIVE) as archive:
        ids = validation_ids(archive)
        if args.smoke:
            ids = ids[:5]
        predictions, status = export_method(archive, ids, 'validation-row-study', 'layoutlmv3', settings, 4)
    if status['statuses'] != {'completed': len(ids)}:
        raise ValueError('At least one validation invoice failed extraction.')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.output.parent) as temp:
        staged = Path(temp) / 'predictions'
        path = staged / 'layoutlmv3-lir.json'
        write_json(path, predictions)
        write_json(staged / 'summary.json', {
            'scope': 'inspected DocILE validation', 'smoke': args.smoke, 'documents': len(ids),
            'archive_sha256': training['archive_sha256'], 'settings': settings,
            'prediction_sha256': sha256_file(path), **status,
        })
        staged.rename(args.output)
    print(f'Validation predictions: {args.output}')


def metrics(counts):
    denominator = 2 * counts['tp'] + counts['fp'] + counts['fn']
    return {**counts, 'f1': 2 * counts['tp'] / denominator if denominator else 0.0}


def matching_counts(matching):
    return {'tp': len(matching.matches), 'fp': len(matching.false_positives),
            'fn': len(matching.false_negatives)}


def confidence_band(score):
    if score is None:
        return 'unscored'
    for lower, upper in ((0, .5), (.5, .7), (.7, .8), (.8, .9), (.9, .95), (.95, .99)):
        if score < upper:
            return f'[{lower}, {upper})'
    return '[0.99, 1]'


def accumulate_diagnostics(totals, grouped, strict, pcc, get_matches):
    # Keep exact matches fixed so the extra matches do not displace existing ones.
    relaxed = get_matches(strict.false_positives, strict.false_negatives, pcc, iou_threshold=.5)
    for label, counts in totals.items():
        counts['with_row_assignment'].update(matching_counts(grouped.filter(fieldtype=label)))
        field_matches = strict.filter(fieldtype=label)
        counts['without_row_assignment'].update(matching_counts(field_matches))
        counts['extra_matches_at_pcc_iou_0_5'] += len(relaxed.filter(fieldtype=label).matches)
        for prediction, annotation in field_matches.ordered_predictions_with_match:
            band = counts['strict_matches_by_confidence'].setdefault(
                confidence_band(prediction.score), Counter(tp=0, fp=0)
            )
            band['tp' if annotation is not None else 'fp'] += 1


def score(args):
    from docile.dataset import CachingConfig, Dataset, Field
    from docile.evaluation.line_item_matching import get_lir_matches
    from docile.evaluation.pcc import get_document_pccs
    from docile.evaluation.pcc_field_matching import get_matches

    if args.output.exists():
        raise ValueError('Choose a new score report.')
    summary = json.loads((args.predictions / 'summary.json').read_bytes())
    path = args.predictions / 'layoutlmv3-lir.json'
    if sha256_file(path) != summary['prediction_sha256'] or sha256_file(ARCHIVE) != summary['archive_sha256']:
        raise ValueError('The saved predictions or annotation archive differ from the recorded run.')
    ours = json.loads(path.read_bytes())
    with ZipFile(ARCHIVE) as archive:
        ids = validation_ids(archive)
    ids = ids[:5] if summary['smoke'] else ids
    if set(ids) != ours.keys():
        raise ValueError('The saved predictions do not cover the expected validation invoices.')
    with ZipFile(DESTINATION / ARCHIVES['synthetic']) as release:
        names = [name for name in release.namelist() if name.endswith('/val_predictions_LIR.json')]
        if len(names) != 1:
            raise ValueError('Expected one organizer LIR validation prediction file.')
        organizer = json.loads(release.read(names[0]))
    if any(docid not in organizer for docid in ids):
        raise ValueError('The organizer predictions do not cover the paired workload.')
    methods = {'our_synthetic': ours, 'organizer_synthetic': organizer}
    modes = ('with_row_assignment', 'without_row_assignment')
    totals = {name: {mode: Counter(tp=0, fp=0, fn=0) for mode in modes} for name in methods}
    diagnostics = {
        name: {
            label: {
                **{mode: Counter(tp=0, fp=0, fn=0) for mode in modes},
                'extra_matches_at_pcc_iou_0_5': 0,
                'strict_matches_by_confidence': {},
            }
            for label in LINE_ITEM_LABELS
        }
        for name in methods
    } if args.diagnose_fields else {}
    per_document = {}
    dataset = Dataset('validation-row-study', ARCHIVE, docids=ids, load_annotations=False,
                      load_ocr=False, cache_images=CachingConfig.OFF)
    for index, document in enumerate(dataset, 1):
        docid = document.docid
        per_document[docid] = {}
        with document:
            gold = [field for field in document.annotation.li_fields if field.fieldtype in LABELS]
            pcc = get_document_pccs(document)
            for name, predictions in methods.items():
                fields = [Field.from_dict({k: v for k, v in field.items() if k != 'groups'})
                          for field in predictions[docid] if field['fieldtype'] in LABELS]
                grouped, _ = get_lir_matches(fields, gold, pcc)
                grouped = grouped.filter(exclude_only_for_ap=True)
                localized = get_matches([field for field in fields if not field.use_only_for_ap], gold, pcc)
                if diagnostics:
                    accumulate_diagnostics(diagnostics[name], grouped, localized, pcc, get_matches)
                counts_by_mode = {}
                for mode, matching in zip(modes, (grouped, localized), strict=True):
                    counts = matching_counts(matching)
                    totals[name][mode].update(counts)
                    counts_by_mode[mode] = counts
                per_document[docid][name] = counts_by_mode
        if index % 50 == 0 or index == len(ids):
            print(f'Scored {index}/{len(ids)} validation invoices.', flush=True)
    results = {name: {mode: metrics(counts) for mode, counts in result.items()} for name, result in totals.items()}
    report = {'scope': summary['scope'], 'smoke': summary['smoke'], 'documents': len(ids),
              'labels': LINE_ITEM_LABELS, 'checkpoint_sha256': summary['settings']['checkpoint_sha256'],
              'results': results, 'per_document': per_document}
    if diagnostics:
        for labels in diagnostics.values():
            for counts in labels.values():
                for mode in modes:
                    counts[mode] = metrics(counts[mode])
        report['field_diagnostics'] = diagnostics
    write_json(args.output, report)
    for name, result in results.items():
        for mode, counts in result.items():
            print(f"{name} {mode}: {counts['f1']:.2%} F1, {counts['tp']} matched fields.")
    print(f'Validation report: {args.output}')


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)
    inference = commands.add_parser('infer')
    inference.add_argument('--output', type=Path, required=True)
    inference.add_argument('--smoke', action='store_true')
    inference.set_defaults(action=infer)
    scoring = commands.add_parser('score')
    scoring.add_argument('--predictions', type=Path, required=True)
    scoring.add_argument('--output', type=Path, required=True)
    scoring.add_argument('--diagnose-fields', action='store_true',
                         help='Report per-field scores, localization near misses, and confidence bands.')
    scoring.set_defaults(action=score)
    args = parser.parse_args()
    args.action(args)
