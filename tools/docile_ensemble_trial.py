"""Reproduce the DocILE validation ensemble and measure quantity/unit splits separately."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from dataclasses import replace
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from research.data.prepare_docile_pilot import write_json
from research.model.train_invoice_model import ARCHIVE, sha256_file, verify_archive
from tools.docile_roberta_comparison import COMBINED, PLAN, PREDICTIONS, RUNS, read, region
from tools.docile_validation_row_study import validation_ids

REFERENCE = RUNS / 'roberta-comparison-20261215-230000' / 'comparison.json'
LAYOUT = COMBINED / 'combined-predictions.json'
CONFIDENCE = .99
QTY = 'line_item_quantity'
UNIT = 'line_item_units_of_measure'
SPOTS = re.compile(r'\s*\d+\s*(spots)', re.I | re.ASCII)
COMPOUND = re.compile(r'(\d+(?:[.,]\d+)?)\s*([a-z]{1,12})', re.I | re.ASCII)
MIN_EXAMPLES, MIN_LAYOUTS = 5, 2


def ensemble(primary, secondary, pcc):
    """Keep RoBERTa's geometry and rows. Agreement uses only page, OCR centers and type."""
    keys = {(f.fieldtype, key) for f in secondary if (key := region(f, pcc))}
    return [f for f in primary if (f.score is not None and f.score >= CONFIDENCE)
            or (f.fieldtype, region(f, pcc)) in keys]


def supported_units(annotations):
    """Only count units with support across fitting layouts."""
    examples, layouts = Counter(), defaultdict(set)
    for ann in annotations:
        for f in ann['line_item_extractions']:
            if f['fieldtype'] != UNIT:
                continue
            token = (f['text'] or '').strip().lower()
            if re.fullmatch('[a-z]{1,12}', token) and token != 'spots':
                examples[token] += 1
                layouts[token].add(ann['metadata']['cluster_id'])
    return {t: {'examples': n, 'layouts': len(layouts[t])} for t, n in examples.items()
            if n >= MIN_EXAMPLES and len(layouts[t]) >= MIN_LAYOUTS}


def split_units(fields, extra_units=()):
    """Repeat the narrow SPOTS trial exactly. Optional extra units use fitting support."""
    result, edits = [], Counter()
    for f in fields:
        text = f.text or ''
        if f.fieldtype not in (QTY, UNIT) or f.use_only_for_ap:
            result.append(f)
            continue
        match = SPOTS.fullmatch(text)
        if match:
            start = match.start(1)
        else:
            match = COMPOUND.fullmatch(text)
            if not match or match[2].lower() not in extra_units:
                result.append(f)
                continue
            start = match.start(2)
        left, top, right, bottom = f.bbox.to_tuple()
        mid = right - (len(text) - start) * (right - left) / len(text)
        if not left < mid < right or top >= bottom:
            result.append(f)
            continue
        result.extend([
            replace(f, fieldtype=QTY, text=text[:start], bbox=replace(f.bbox, right=mid)),
            replace(f, fieldtype=UNIT, text=text[start:], bbox=replace(f.bbox, left=mid)),
        ])
        edits[text[start:].lower()] += 1
    return result, edits


def parse(records):
    from docile.dataset import Field, LIR_FIELDTYPES
    fields = [Field.from_dict({k: v for k, v in f.items() if k != 'groups'})
              for f in records if not f.get('use_only_for_ap')]
    if any(f.line_item_id is None or f.fieldtype not in LIR_FIELDTYPES for f in fields):
        raise ValueError('Each prediction must have a Task 2 type and a row ID.')
    return fields


def predict(primary, secondary, pcc, pages, units):
    from tools.docile_schedule_trial import variants
    processed, decisions = variants(primary, pcc, pages)
    raw, layout, cleaned = parse(primary), parse(secondary), parse(processed['combined'])
    hybrid = ensemble(cleaned, layout, pcc)
    arms = {'roberta': raw, 'layout': layout, 'cleaned': cleaned, 'hybrid': hybrid}
    arms['raw_spots'], decisions['raw_splits'] = split_units(raw)
    arms['spots'], decisions['spots_splits'] = split_units(hybrid)
    arms['extended'], extended = split_units(hybrid, units)
    decisions['extra_splits'] = extended - decisions['spots_splits']
    decisions['filtered_fields'] = len(cleaned) - len(hybrid)
    return arms, decisions


def summarize(ids, matches, decisions, layouts):
    from docile.evaluation.evaluate import compute_metrics
    scores, splits = {}, {}
    for arm, records in matches.items():
        subset = {i: records[i] for i in ids}
        scores[arm] = {'lir': compute_metrics(subset)}
        for ft in (QTY, UNIT, 'line_item_description'):
            scores[arm][ft] = compute_metrics({i: m.filter(fieldtype=ft) for i, m in subset.items()})
    for key in ('raw_splits', 'spots_splits', 'extra_splits'):
        changed = [i for i in ids if decisions[i][key]]
        splits[key] = {'documents': len(changed), 'documents_per_layout': Counter(layouts[i] for i in changed),
                       'by_unit': sum((decisions[i][key] for i in changed), Counter())}
    return {'documents': len(ids), 'layouts': len({layouts[i] for i in ids}),
            'scores': scores, 'splits': splits}


def cohorts(ids, layouts, plan):
    zero, strict = set(plan['zero']), set(plan['strict'])
    if (len(zero) != len(plan['zero']) or len(strict) != len(plan['strict'])
            or not strict <= zero <= set(ids) or {i: layouts[i] for i in zero} != plan['holdout_layouts']):
        raise ValueError('Saved validation cohorts disagree with the annotations.')
    return {'validation': ids, 'zero': sorted(zero), 'strict': sorted(strict),
            'familiar': sorted(set(ids) - zero),
            'without_spots_layout': [i for i in ids if layouts[i] != 930],
            'zero_excluding_schedule': [i for i in sorted(zero) if layouts[i] != 938]}


def check_split(ids, fitting, primary, secondary):
    if set(ids) != primary.keys() or set(ids) != secondary.keys() or set(ids).intersection(fitting):
        raise ValueError('Expected complete validation predictions disjoint from fitting examples.')


def run(output):
    from docile.dataset import CachingConfig, Dataset
    from docile.evaluation.line_item_matching import get_lir_matches
    from docile.evaluation.pcc import get_document_pccs
    from tools.docile_organizer_finetune import fitting_order
    if output.exists() or output.resolve().parent != RUNS.resolve():
        raise ValueError('Choose a new folder directly under the private organizer run directory.')
    reference = read(REFERENCE)
    inputs = {'archive_sha256': verify_archive(), 'roberta_sha256': sha256_file(PREDICTIONS),
              'combined_sha256': sha256_file(LAYOUT), 'plan_sha256': sha256_file(PLAN)}
    if any(reference[k] != v for k, v in inputs.items()):
        raise ValueError('Inputs differ from the saved RoBERTa comparison.')
    plan, primary, secondary = read(PLAN), read(PREDICTIONS), read(LAYOUT)
    fitting = sorted(fitting_order())
    with ZipFile(ARCHIVE) as archive:
        ids = validation_ids(archive)
        check_split(ids, fitting, primary, secondary)
        units = supported_units(json.loads(archive.read(f'annotations/{i}.json')) for i in fitting)

    dataset = Dataset('ensemble-validation', ARCHIVE, docids=ids, load_annotations=False,
                      load_ocr=False, cache_images=CachingConfig.OFF)
    outputs = {arm: {} for arm in ('hybrid', 'spots', 'extended')}
    decisions, layouts, matches = {}, {}, defaultdict(dict)
    for n, doc in enumerate(dataset, 1):
        i = doc.docid
        with doc:
            pcc = get_document_pccs(doc)
            arms, decisions[i] = predict(primary[i], secondary[i], pcc, doc.ocr.content['pages'], units)
            for name in outputs:
                outputs[name][i] = [f.to_dict() for f in arms[name]]
            gold = doc.annotation.li_fields
            layouts[i] = doc.annotation.cluster_id
            cache = {}
            for name, fields in arms.items():
                key = tuple(fields)
                if key not in cache:
                    cache[key] = get_lir_matches(fields, gold, pcc)[0]
                matches[name][i] = cache[key]
        if n % 100 == 0:
            print(f'Scored {n}/{len(ids)} validation invoices.', flush=True)

    results = {}
    for group, selected in cohorts(ids, layouts, plan).items():
        results[group] = summarize(selected, matches, decisions, layouts)
        scores = results[group]['scores']
        if group in reference['results']['combined']:
            for arm in ('roberta', 'layout'):
                prior = reference['results']['combined'][group]['scores'][arm]
                if any(scores[arm]['lir'][k] != prior[k] for k in ('TP', 'FP', 'FN')):
                    raise ValueError(f'Baseline mismatch for {arm} on {group}.')
        print(group, {k: round(v['lir']['f1'] * 100, 4) for k, v in scores.items()})
    print('Validation splits', results['validation']['splits'])
    report = {'scope': 'Exploratory validation only. No official test predictions.',
              'inputs': inputs, 'reference_sha256': sha256_file(REFERENCE),
              'confidence': CONFIDENCE, 'fitting_documents': len(fitting),
              'fitting_ids_sha256': hashlib.sha256(json.dumps(fitting).encode()).hexdigest(),
              'extra_units': units, 'min_examples': MIN_EXAMPLES, 'min_layouts': MIN_LAYOUTS,
              'cohorts': results, 'code_sha256': {name: sha256_file(Path(__file__).with_name(name)) for name in
                  (Path(__file__).name, 'docile_roberta_comparison.py', 'docile_schedule_trial.py',
                   'docile_schedule_dates.py', 'docile_within_row_merge_trial.py', 'docile_organizer_finetune.py')}}
    with TemporaryDirectory(dir=RUNS) as temp:
        stage = Path(temp) / 'results'
        write_json(stage / 'decisions.json', decisions)
        for name, records in outputs.items():
            write_json(stage / f'{name}-predictions.json', records)
        report['outputs_sha256'] = {p.name: sha256_file(p) for p in stage.glob('*.json')}
        write_json(stage / 'comparison.json', report)
        stage.rename(output)
    print('Private report:', output / 'comparison.json')


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=RUNS / datetime.now().strftime('ensemble-%Y%m%d-%H%M%S'))
    try:
        run(parser.parse_args().output)
    except ValueError as error:
        parser.error(str(error))
