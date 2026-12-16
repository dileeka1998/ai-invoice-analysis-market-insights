"""Manual, resumable CPU run for the matched exposure study. Never exports test predictions."""
from argparse import ArgumentParser
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from research.data.prepare_docile_pilot import write_json
from tools.docile_matched_exposure import (
    ARMS, BASE, DESCRIPTION, MODEL_DIR, RUNS, SEED, UPSTREAM, dataset, load_model, make_plan,
    organizer_source, organizer_targets, poppler_directory, read, run_organizer_inference,
    sample_pairs, sha256_file, summarize, train,
)


def verify_checks(study, plan):
    digest = sha256_file(study / 'plan.json')
    probe, smoke = (read(study / name) for name in ('probe.json', 'smoke.json'))
    if any(r['plan_sha256'] != digest for r in (probe, smoke)):
        raise ValueError('Short checks belong to a different plan.')
    sample = sample_pairs(plan['pairs'])
    for row, pair in zip(probe['rows'], sample, strict=True):
        if row['cluster'] != pair['cluster'] or any(
                row[a]['document_id'] != pair[a]['document_id'] or row[a]['page'] != pair[a]['page']
                for a in ARMS):
            raise ValueError('Probe sample differs from the planned pairs.')
    if not all(summarize(probe['rows'], plan['pairs'])['checks'].values()):
        raise ValueError('The learning signal did not meet the prespecified thresholds.')
    if len(set(smoke['documents'])) != 5 or any(
            smoke['arms'][a]['update']['document_id'] != sample[0][a]['document_id']
            or 'inferred' not in smoke['arms'][a]['scores'] for a in ARMS):
        raise ValueError('Both one-update smoke checks must have completed.')
    return digest


def bootstrap(counts, layouts, ids):
    """Resample whole clusters jointly and compute micro-F1 from the pooled counts."""
    import numpy as np
    clusters = sorted({layouts[i] for i in ids})
    index = {c: j for j, c in enumerate(clusters)}
    grouped = np.zeros((len(clusters), 3, 3), dtype=np.int64)
    for i in ids:
        for j, arm in enumerate(('frozen', *ARMS)):
            grouped[index[layouts[i]], j] += counts[arm][i]
    weights = np.random.default_rng(SEED).multinomial(len(clusters), [1 / len(clusters)] * len(clusters), 10000)
    totals = (weights @ grouped.reshape(len(clusters), -1)).reshape(-1, 3, 3)
    tp, fp, fn = totals.transpose(2, 0, 1)
    denom = 2 * tp + fp + fn
    scores = np.divide(200. * tp, denom, out=np.zeros_like(tp, dtype=float), where=denom > 0)
    return {arm: np.percentile(scores[:, 2] - scores[:, j], [2.5, 97.5]).tolist()
            for j, arm in enumerate(('frozen', 'control'))}


def evaluate(plan, predictions):
    from docile.dataset import Field
    from docile.evaluation import evaluate_dataset
    data = dataset(plan['zero'])
    scores, counts = {}, {}
    for arm, records in predictions.items():
        fields = {i: [Field.from_dict({k: v for k, v in f.items() if k != 'groups'})
                      for f in records[i]] for i in plan['zero']}
        evaluation = evaluate_dataset(data, {}, fields)
        scores[arm] = {s: {'lir': evaluation.get_metrics('lir', docids=plan[s]),
                           'description': evaluation.get_metrics('lir', fieldtype=DESCRIPTION, docids=plan[s])}
                       for s in ('zero', 'strict')}
        counts[arm] = {}
        for i, match in evaluation.task_to_docid_to_matching['lir'].items():
            m = match.filter(exclude_only_for_ap=True)
            counts[arm][i] = [len(m.matches), len(m.false_positives), len(m.false_negatives)]
    comparisons = {}
    for s in ('zero', 'strict'):
        intervals = bootstrap(counts, plan['holdout_layouts'], plan[s])
        t = scores['treatment'][s]
        comparisons[s] = {
            a: {'gain_pp': 100 * (t['lir']['f1'] - scores[a][s]['lir']['f1']),
                'paired_layout_95_pct_pp': intervals[a],
                'description_recall_change_pp': 100 * (t['description']['recall'] -
                                                        scores[a][s]['description']['recall'])}
            for a in ('frozen', 'control')}
    passed = all(v['gain_pp'] >= 1 and v['paired_layout_95_pct_pp'][0] > 0
                 and v['description_recall_change_pp'] >= 0 for v in comparisons['zero'].values())
    passed = passed and all(v['gain_pp'] > 0 for v in comparisons['strict'].values())
    return {'scores': scores, 'treatment_vs': comparisons, 'passes_development_criteria': passed,
            'paired_layout_resamples': 10000, 'seed': SEED, 'per_document_tp_fp_fn': counts}


def run_arm(study, digest, plan, arm, source, processor, helpers, poppler):
    """Commit completed stages separately so a stopped inference can reuse its checkpoint."""
    out = study / arm
    selected = [pair[arm] for pair in plan['pairs']]
    if not out.exists():
        print(f'Training {arm} on {len(selected)} matched pages.', flush=True)
        model = load_model()
        data = dataset([row['document_id'] for row in selected])
        from docile.dataset import document_images
        with patch.object(document_images, 'convert_from_bytes',
                          partial(document_images.convert_from_bytes, poppler_path=poppler)):
            history = train(model, data, processor, helpers, selected, 'cpu')
        with TemporaryDirectory(dir=study) as temp:
            pending = Path(temp) / arm
            model.save_pretrained(pending / 'checkpoint', safe_serialization=True)
            write_json(pending / 'training.json', {
                'arm': arm, 'plan_sha256': digest, 'updates': history,
                'checkpoint_sha256': sha256_file(pending / 'checkpoint/model.safetensors')})
            pending.rename(out)
        del model
    training = read(out / 'training.json')
    checkpoint = out / 'checkpoint'
    if (training['arm'] != arm or training['plan_sha256'] != digest
            or training['checkpoint_sha256'] != sha256_file(checkpoint / 'model.safetensors')
            or [(r['document_id'], r['page']) for r in training['updates']] !=
               [(r['document_id'], r['page']) for r in selected]):
        raise ValueError('Saved checkpoint or update sequence differs from the planned arm.')
    prediction_path = out / 'zero-shot.json'
    if not prediction_path.exists():
        with TemporaryDirectory(dir=study) as temp:
            directory = Path(temp) / 'prediction'
            run_organizer_inference(source, dataset(plan['zero']), checkpoint, directory, poppler, evaluate=False)
            (directory / 'val_predictions_LIR.json').rename(prediction_path)
    records = read(prediction_path)
    if set(records) != set(plan['zero']):
        raise ValueError('Missing or extra evaluation documents.')
    return records


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--study', type=Path, required=True)
    parser.add_argument('--check-only', action='store_true', help='Check plan and short reports without training.')
    args = parser.parse_args()
    study = args.study.resolve()
    if study.parent != RUNS.resolve() or (study / 'comparison.json').exists():
        parser.error('Choose an unfinished matched study directly under the organizer run folder.')
    source, revision = organizer_source(UPSTREAM)
    plan = make_plan(revision)
    if read(study / 'plan.json') != plan:
        raise ValueError('The matched plan changed.')
    digest = verify_checks(study, plan)
    print(f"Verified {len(plan['pairs'])} pairs across {plan['layouts']} layouts.", flush=True)
    if args.check_only:
        return
    import torch
    from transformers import LayoutLMv3Processor
    torch.set_num_threads(4)
    processor = LayoutLMv3Processor.from_pretrained(MODEL_DIR, apply_ocr=False, local_files_only=True)
    helpers = organizer_targets(source)
    poppler = poppler_directory(None, UPSTREAM)
    predictions = {'frozen': read(BASE / 'val_predictions_LIR.json')}
    for arm in ARMS:
        predictions[arm] = run_arm(study, digest, plan, arm, source, processor, helpers, poppler)
    report = evaluate(plan, predictions)
    report.update(plan_sha256=digest, scope=plan['scope'])
    write_json(study / 'comparison.json', report)
    print(report['treatment_vs'])
    print('Development criteria met:', report['passes_development_criteria'])
    print('Private comparison:', study / 'comparison.json')


if __name__ == '__main__':
    main()
