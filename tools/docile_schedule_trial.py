"""Score frozen, description-only, date-only and combined DocILE validation predictions."""
from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from docile.dataset import CachingConfig, Dataset
from docile.evaluation.evaluate import compute_metrics
from docile.evaluation.pcc import get_document_pccs

from research.data.prepare_docile_pilot import ROOT, write_json
from research.model.train_invoice_model import ARCHIVE, sha256_file, verify_archive
from tools import docile_schedule_dates as dates
from tools import docile_within_row_merge_trial as merge
from tools.docile_organizer_finetune import fitting_order
from tools.docile_validation_row_study import validation_ids

RUNS = ROOT / '.local-runs/docile-organizer-reproduction'
BASE = RUNS / 'full-20261215-070724-669'
MERGED = RUNS / 'within-row-column-check-20261215-140901-268'
PLAN = RUNS / 'matched-exposure-20261215-02/plan.json'
ARMS = ('frozen', 'description', 'date', 'combined')
DISCOVERY_LAYOUT = 938  # Only for reporting sensitivity after scoring.


def read(path):
    return json.loads(path.read_bytes())


def screen_fitting(archive):
    """Check risks to annotated dates. This is an OCR screen, not fitting prediction F1."""
    ids = fitting_order()
    counts = Counter(documents=len(ids), protected_pages=0, protected_dates=0,
                     schedule_pages=0, at_risk_dates=0)
    for docid in ids:
        pages = json.loads(archive.read(f'ocr/{docid}.json'))['pages']
        for page, ocr in enumerate(pages):
            centers, status = dates.schedule_markers(ocr)
            if not centers:
                continue
            gold = json.loads(archive.read(f'annotations/{docid}.json'))['line_item_extractions']
            aligned = sum(f['fieldtype'] == dates.DATE and f['page'] == page and dates.covers_marker(f, centers)
                          for f in gold)
            if status == 'protected_by_price':
                counts['protected_pages'] += 1
                counts['protected_dates'] += aligned
            else:
                counts['schedule_pages'] += 1
                counts['at_risk_dates'] += aligned
    return dict(counts)


def variants(original, pcc, pages):
    markers = [dates.schedule_markers(page) for page in pages]
    descriptions, joins = merge.repair_descriptions(original, pcc, blocked=[])
    date_only, removed = dates.filter_dates(original, markers)
    combined, after_merge = dates.filter_dates(descriptions, markers)
    if [original[i] for i in removed] != [descriptions[i] for i in after_merge]:
        raise ValueError('Description merging changed the date decisions.')
    changes = {'removed_date_indices': removed, 'description_joins': joins,
               'pages': [{'page': n, 'date_time_entries': len(points), 'decision': reason}
                         for n, (points, reason) in enumerate(markers) if points]}
    return {'frozen': original, 'description': descriptions, 'date': date_only, 'combined': combined}, changes


def score_document(arms, gold, pcc):
    results, matched = {}, {}
    for arm, records in arms.items():
        # Reuse only identical record lists. Recompute row assignment for every change.
        same = next((name for name in results if records == arms[name]), None)
        result = results[same] if same else merge.score_predictions(records, gold, pcc)
        results[arm] = result
        matched[arm] = {id(pair.gold) for pair in result.filter(exclude_only_for_ap=True).matches}
    deltas = {}
    for arm, reference in [('description', 'frozen'), ('date', 'frozen'), ('combined', 'frozen'),
                           ('combined', 'description')]:
        deltas[f'{arm}_vs_{reference}'] = {
            'gained': len(matched[arm] - matched[reference]), 'lost': len(matched[reference] - matched[arm])}
    return results, deltas


def summarize(ids, matches, decisions, clusters):
    cohort = {'documents': len(ids), 'layouts': len({clusters[i] for i in ids}), 'scores': {}}
    for arm in ARMS:
        subset = {i: matches[arm][i] for i in ids}
        scores = {'lir': compute_metrics(subset)}
        for key, field in [('date', dates.DATE), ('description', merge.DESCRIPTION)]:
            scores[key] = compute_metrics({i: m.filter(fieldtype=field) for i, m in subset.items()})
        cohort['scores'][arm] = scores
    cohort['changes'] = {}
    for comparison in ('date_vs_frozen', 'description_vs_frozen', 'combined_vs_frozen', 'combined_vs_description'):
        arm, ref = comparison.split('_vs_')
        delta = [decisions[i]['matches'][comparison] for i in ids]
        cohort['changes'][comparison] = {
            'gain_pp': 100 * (cohort['scores'][arm]['lir']['f1'] - cohort['scores'][ref]['lir']['f1']),
            'gained': sum(x['gained'] for x in delta), 'lost': sum(x['lost'] for x in delta)}
    for name, key in [('date', 'removed_date_indices'), ('description', 'description_joins')]:
        changed = [i for i in ids if decisions[i][key]]
        cohort[name + '_changes'] = {'documents': len(changed), 'layouts': len({clusters[i] for i in changed}),
                                     'count': sum(len(decisions[i][key]) for i in changed)}
    return cohort


def trial(output):
    if output.exists() or output.resolve().parent != RUNS.resolve():
        raise ValueError('Choose a fresh private study folder directly under the organizer run directory.')
    frozen_path = BASE / 'val_predictions_LIR.json'
    original = read(frozen_path)
    reference, prior, plan = read(BASE / 'comparison.json'), read(MERGED / 'comparison.json'), read(PLAN)
    if (reference['checkpoint_sha256'] != prior['checkpoint_sha256']
            or reference['checkpoint_sha256'] != plan['checkpoint_sha256']
            or sha256_file(frozen_path) != prior['original_predictions_sha256']
            or verify_archive() != plan['archive_sha256']):
        raise ValueError('Inconsistent checkpoint, archive or frozen predictions.')
    with ZipFile(ARCHIVE) as archive:
        ids = validation_ids(archive)
        if set(ids) != original.keys():
            raise ValueError('Expected exactly the official validation IDs.')
        fitting = screen_fitting(archive)
    print('Fitting OCR screen:', fitting, flush=True)
    data = Dataset('schedule-validation', ARCHIVE, docids=ids, load_annotations=False,
                   load_ocr=False, cache_images=CachingConfig.OFF)
    predictions = {a: {} for a in ('date', 'combined')}
    matches = {a: {} for a in ARMS}
    decisions, clusters = {}, {}
    for n, document in enumerate(data, 1):
        i = document.docid
        with document:
            pcc = get_document_pccs(document)
            arms, decisions[i] = variants(original[i], pcc, document.ocr.content['pages'])
            results, decisions[i]['matches'] = score_document(arms, document.annotation.li_fields, pcc)
            clusters[i] = document.annotation.cluster_id
            for arm in ARMS:
                matches[arm][i] = results[arm]
            for arm in predictions:
                predictions[arm][i] = arms[arm]
        if n % 100 == 0:
            print(f'Scored {n}/{len(ids)} validation documents.', flush=True)
    zero, strict = plan['zero'], plan['strict']
    if (len(set(zero)) != len(zero) or len(set(strict)) != len(strict)
            or not set(strict) <= set(zero) <= set(ids)
            or {i: clusters[i] for i in zero} != plan['holdout_layouts']):
        raise ValueError('The validation cohorts differ from the recorded plan.')
    groups = {'validation': ids, 'zero': zero, 'strict': strict}
    groups.update({name + '_excluding_discovery': [i for i in group if clusters[i] != DISCOVERY_LAYOUT]
                   for name, group in groups.items()})
    cohorts = {name: summarize(group, matches, decisions, clusters) for name, group in groups.items()}
    scores = cohorts['validation']['scores']
    if scores['frozen']['lir'] != reference['inferred'] or scores['description']['lir'] != prior['repaired']:
        raise ValueError('Previous validation metrics did not reproduce.')
    report = {
        'scope': 'Inspected validation, post-processing only. Discovery layout informed the rule.',
        'discovery_layout': DISCOVERY_LAYOUT, 'fitting_ocr_screen': fitting, 'cohorts': cohorts,
        'checkpoint_sha256': reference['checkpoint_sha256'], 'archive_sha256': plan['archive_sha256'],
        'inputs_sha256': {p.name: sha256_file(p) for p in
                          (frozen_path, PLAN, Path(__file__), Path(dates.__file__), Path(merge.__file__))},
        'outputs_sha256': {},
    }
    with TemporaryDirectory(dir=RUNS) as temp:
        pending = Path(temp) / 'results'
        files = {f'{a}-predictions.json': rows for a, rows in predictions.items()}
        files['decisions.json'] = {i: row for i, row in decisions.items()
                                   if row['pages'] or row['description_joins']}
        for name, rows in files.items():
            write_json(pending / name, rows)
            report['outputs_sha256'][name] = sha256_file(pending / name)
        write_json(pending / 'comparison.json', report)
        pending.rename(output)
    for name, cohort in cohorts.items():
        print(name, {arm: round(100 * cohort['scores'][arm]['lir']['f1'], 4) for arm in ARMS})
    print('Private report:', output / 'comparison.json')


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    trial(parser.parse_args().output)
