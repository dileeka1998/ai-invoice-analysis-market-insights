"""Tune line-item postprocessing on development records and replay the frozen DocILE inputs."""
import argparse
from collections import defaultdict
from hashlib import sha256
from importlib.metadata import version
import json
from pathlib import Path
import re
from zipfile import ZipFile

from docile.dataset import CachingConfig, Dataset, Field
from docile.evaluation.line_item_matching import get_lir_matches
from docile.evaluation.pcc import get_document_pccs

from contracts.docile_adapter import to_docile
from research.baseline.header_rules import AMOUNT_VALUE
from research.baseline.line_item_rules import FOOTER, HEADINGS, QUANTITY_VALUE
from research.baseline.run_invoice_baseline import tuning_ids
from research.data.invoice_labels import AMOUNT, DESCRIPTION, LINE_ITEM_LABELS, QUANTITY
from research.data.prepare_docile_pilot import ROOT
from research.data.shared_ocr import PREPARATION
from research.evaluation.analyze_eval03 import checked_pairs, paired_interval
from research.evaluation.check_docile_scorer import SCORER_VERSION
from research.evaluation.freeze_experiment import FINAL_SPLITS, OUTPUT
from research.model.train_invoice_model import ARCHIVE

PRIMARY = next(iter(FINAL_SPLITS))
CANDIDATES = (
    'layoutlmv3', 'confidence-035', 'confidence-045', 'supported-rows',
    'prefer-rules', 'prefer-rules-supported', 'plausible-text', 'single-value-per-type',
    'plausible-single-values',
)


def group_rows(fields):
    rows = defaultdict(list)
    for field in fields:
        rows[field.line_item_id].append(field)
    return rows.values()


def plausible(field):
    value = (field.text or '').strip()
    if field.fieldtype == DESCRIPTION:
        words = tuple(re.findall(r'[a-z0-9]+', value.casefold()))
        return bool(value) and not FOOTER.match(value) and words not in HEADINGS
    pattern = QUANTITY_VALUE if field.fieldtype == QUANTITY else AMOUNT_VALUE
    return bool(pattern.fullmatch(value))


def single_value_per_type(model):
    retained = []
    for row in group_rows(model):
        best = {}
        for field in row:
            key = field.page, field.fieldtype
            if key not in best or field.score > best[key].score:
                best[key] = field
        retained.extend(best.values())
    return retained


def apply_policy(name, model, rules):
    if name == 'rules':
        return rules
    if name == 'layoutlmv3':
        return model
    if name in ('plausible-text', 'plausible-single-values'):
        model = [field for field in model if plausible(field)]
        if name == 'plausible-text':
            return model
    if name in ('single-value-per-type', 'plausible-single-values'):
        return single_value_per_type(model)
    if name.startswith('confidence-'):
        cutoff = int(name.split('-')[1]) / 100
        return [field for field in model if field.score >= cutoff]
    if name.startswith('prefer-rules'):
        supported_pages = defaultdict(int)
        for row in group_rows(rules):
            if {DESCRIPTION, AMOUNT} <= {field.fieldtype for field in row}:
                supported_pages[row[0].page] += 1
        if supported_pages and {field.page for field in model} <= supported_pages.keys() and all(
            count >= 2 for count in supported_pages.values()
        ):
            return rules
        if name == 'prefer-rules':
            return model
    return [
        field for row in group_rows(model)
        if len({item.fieldtype for item in row}) >= 2 or max(item.score for item in row) >= 0.8
        for field in row
    ]


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def fields(record, docid):
    return [Field.from_dict(field) for field in to_docile(record, 'LIR')[docid]
            if field['fieldtype'] in LINE_ITEM_LABELS]


def counts_for(ids, paths, settings, policies, hashes=None):
    documents = Dataset('lir-followup', ARCHIVE, docids=ids, load_annotations=False,
                        load_ocr=False, cache_images=CachingConfig.OFF)
    counts = {name: {} for name in policies}
    for document in documents:
        docid = document.docid
        with document:
            gold = [field for field in document.annotation.li_fields if field.fieldtype in LINE_ITEM_LABELS]
            if not gold:
                continue
            centres = get_document_pccs(document)
        pair = {}
        fingerprints = set()
        for method, directory in paths.items():
            path = directory / f'{docid}.json'
            if hashes is not None and digest(path) != hashes[method][docid]:
                raise ValueError('A cached prediction differs from the original attempt.')
            record = read(path)
            info = record['method']
            expected = settings[method]
            checkpoint = ('sha256:' + expected['checkpoint_sha256']) if method == 'layoutlmv3' else None
            if info['configuration_id'] != expected['revision'] or info['model_revision'] != checkpoint:
                raise ValueError('Cached predictions use a different method or checkpoint.')
            fingerprints.add((record['document']['source_sha256'], info['ocr']['input_sha256']))
            pair[method] = fields(record, docid)
        if len(fingerprints) != 1:
            raise ValueError('The cached model and rules predictions use different inputs.')
        for name in policies:
            predicted = apply_policy(name, pair['layoutlmv3'], pair['rules'])
            matching, _ = get_lir_matches(predicted, gold, centres, iou_threshold=1.0)
            counts[name][docid] = {
                'TP': len(matching.matches), 'FP': len(matching.false_positives), 'FN': len(matching.false_negatives),
            }
    return counts


def summarize(counts):
    tp, fp, fn = (sum(row[key] for row in counts.values()) for key in ('TP', 'FP', 'FN'))
    return {'documents': len(counts), 'TP': tp, 'FP': fp, 'FN': fn,
            'f1': 2 * tp / (2 * tp + fp + fn)}


def tune(args, manifest):
    sweep = ROOT / manifest['evidence']['sweep']['file']
    if digest(sweep) != manifest['evidence']['sweep']['sha256']:
        raise ValueError('The frozen tuning sweep changed.')
    window = sweep.parent
    summary = window / 'summary.json'
    if digest(summary) != read(sweep)['window_run_sha256']:
        raise ValueError('The frozen tuning run changed.')
    ids = sorted(read(summary)['source_document_ids'])
    with ZipFile(ARCHIVE) as archive:
        if len(ids) != len(set(ids)) or not set(ids) <= set(tuning_ids(PREPARATION, archive)):
            raise ValueError('The tuning invoices must come from the development split.')
    scores = counts_for(
        ids, {'layoutlmv3': window / 'extractions', 'rules': args.rules_run / 'extractions'},
        manifest['methods'], ('rules', *CANDIDATES),
    )
    summaries = {name: summarize(counts) for name, counts in scores.items()}
    selected = max(CANDIDATES, key=lambda name: summaries[name]['f1'])
    return {'selected': selected, 'scores': summaries}


def replay(args, manifest):
    lock = read(args.selection)
    if lock['runner_sha256'] != digest(Path(__file__)) or lock['freeze_sha256'] != digest(OUTPUT / 'manifest.json'):
        raise ValueError('The tuned policy or evaluation freeze changed after selection.')
    selected = lock['selected']
    if selected == 'layoutlmv3' or selected not in CANDIDATES:
        raise ValueError('The tuning run must select an improvement before replay.')
    run = args.reserved_run
    plan_path = run / 'plan.json'
    plan = read(plan_path)
    if (
        plan['mode'] != 'reserved' or plan['freeze_sha256'] != lock['freeze_sha256']
        or read(run / 'inference-completed.json')['plan_sha256'] != digest(plan_path)
    ):
        raise ValueError('The replay needs the original completed reserved run.')
    ids = plan['ids'][PRIMARY]
    batches = {method: run / PRIMARY / '1' / method for method in ('rules', 'layoutlmv3')}
    hashes = {}
    for method, batch in batches.items():
        attempts = read(batch / 'attempts.json')
        if [attempt['document_id'] for attempt in attempts] != ids or any(
            attempt['status'] != 'completed' for attempt in attempts
        ):
            raise ValueError('Replay requires all archived first attempts to be complete.')
        hashes[method] = {attempt['document_id']: attempt['sha256'] for attempt in attempts}
    scores = counts_for(ids, {name: path / 'extractions' for name, path in batches.items()},
                        manifest['methods'], ('rules', 'layoutlmv3', selected), hashes)
    for method in batches:
        historic = read(run / 'scoring' / PRIMARY / method / 'counts_by_document.json')['LIR']
        if scores[method] != historic:
            raise ValueError('Replayed per-document counts differ from the official baseline.')
    settings = {'paired_document_resamples': 10000, 'seed': 20261208, 'confidence': 0.95}
    return {
        'selected': selected, 'scores': {name: summarize(counts) for name, counts in scores.items()},
        'paired_deltas': {name: paired_interval(checked_pairs(scores[name], scores[selected]), settings)
                          for name in batches},
        'selection_sha256': digest(args.selection),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)
    development = commands.add_parser('tune')
    development.add_argument('--rules-run', type=Path, required=True)
    development.set_defaults(action=tune)
    followup = commands.add_parser('replay')
    followup.add_argument('--selection', type=Path, required=True)
    followup.add_argument('--reserved-run', type=Path, required=True)
    followup.set_defaults(action=replay)
    for command in (development, followup):
        command.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists() or version('docile-benchmark') != SCORER_VERSION:
        parser.error('Choose a new output path and use the pinned DocILE scorer.')
    freeze = OUTPUT / 'manifest.json'
    result = args.action(args, read(freeze))
    result.update(runner_sha256=digest(Path(__file__)), freeze_sha256=digest(freeze))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x', encoding='utf-8') as stream:
        json.dump(result, stream, indent=2)
        stream.write('\n')
    print(json.dumps(result['scores'], indent=2))
    print(f"Selected policy: {result['selected']}")


if __name__ == '__main__':
    main()
