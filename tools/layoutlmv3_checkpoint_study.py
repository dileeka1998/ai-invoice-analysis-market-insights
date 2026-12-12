"""Compare LayoutLMv3 checkpoint lengths on frozen DocILE development invoices."""
import argparse
from hashlib import file_digest, sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread
from zipfile import ZipFile

from contracts.validate import validate_extraction
from research.baseline.run_invoice_baseline import development_ids
from research.data.prepare_docile_pilot import ROOT, write_json
from research.data.shared_ocr import OCR_REVISION, PREPARATION
from research.evaluation.prediction_policy import evaluation_view
from research.model.layoutlmv3_windows import DEFAULT_OVERLAP
from research.model.predict_windowed import OUTPUT_ROOT, RECONCILED_CONFIGURATION, run as predict_windowed
from research.model.train_invoice_model import ARCHIVE, private_run, sha256_file, verified_checkpoint

THREADS = 4
KILE_CUTOFF = 0.8
LIR_CUTOFF = 0.0


def read(path):
    return json.loads(path.read_bytes())


def watch_window_progress(total, existing, stopped):
    """Report staged predictions without changing the frozen inference runner."""
    last = 0
    observed = set()
    while not stopped.wait(1):
        observed.update(directory for directory in OUTPUT_ROOT.glob('tmp*')
                        if directory.is_dir() and directory not in existing)
        # If another inference run starts, avoid attributing its predictions to this run.
        if len(observed) != 1:
            continue
        traces = next(iter(observed)) / 'run' / 'windows'
        count = sum(1 for _ in traces.glob('*.json'))
        if last < count < total:
            last = count
            print(f'Prediction progress: {count}/{total}', flush=True)


def predict(args):
    with ZipFile(ARCHIVE) as archive:
        _, tuning = development_ids(PREPARATION, archive)
    ids = [] if args.smoke else tuning
    total = len(ids) if ids else 3
    stopped = Event()
    watcher = Thread(target=watch_window_progress, args=(total, set(OUTPUT_ROOT.glob('tmp*')), stopped), daemon=True)
    print(f'Prediction progress: 0/{total}', flush=True)
    watcher.start()
    try:
        path, summary = predict_windowed(private_run(args.checkpoint), ids, DEFAULT_OVERLAP, THREADS)
    finally:
        stopped.set()
        watcher.join()
    print(f"Prediction progress: {summary['validated_records']}/{total}", flush=True)
    print(f'Private predictions: {path.relative_to(ROOT)}')
    print(f"{summary['validated_records']} windowed tuning predictions saved.")


def score(args):
    from docile.dataset import CachingConfig, Dataset

    from research.evaluation.score_development import DevelopmentScorer

    checkpoint = private_run(args.checkpoint)
    _, training = verified_checkpoint(checkpoint)
    window = args.window_run.resolve()
    if window.parent != OUTPUT_ROOT.resolve() or not window.is_dir():
        raise ValueError('Choose an existing MODEL-04 windowed run.')
    destination = window / 'checkpoint-study-scores.json'
    if destination.exists():
        raise ValueError('This windowed run already has a study score.')

    summary_path = window / 'summary.json'
    summary = read(summary_path)
    ids = summary['source_document_ids']
    if (
        summary['split'] != 'tuning' or summary['configuration_id'] != RECONCILED_CONFIGURATION
        or summary['checkpoint_sha256'] != training['checkpoint_sha256']
        or summary['archive_sha256'] != training['archive_sha256']
        or summary['overlap_tokens'] != DEFAULT_OVERLAP or summary['threads'] != THREADS
        or len(ids) != len(set(ids)) or len(ids) != summary['validated_records']
        or {file.stem for file in (window / 'extractions').glob('*.json')} != set(ids)
    ):
        raise ValueError('The prediction run differs from the intended checkpoint or tuning workload.')
    if not args.smoke and training['completed_steps'] not in (300, 600, 1200):
        raise ValueError('Full scoring expects a checkpoint with 300, 600 or 1,200 completed updates.')

    scorer = DevelopmentScorer()
    with ZipFile(ARCHIVE) as archive:
        _, tuning = development_ids(PREPARATION, archive)
        if args.smoke:
            if len(ids) != 3 or not set(ids) <= set(tuning):
                raise ValueError('The smoke score expects three tuning invoices.')
        elif ids != tuning:
            raise ValueError('The full score expects all frozen tuning invoices in order.')
        documents = Dataset('checkpoint-study', ARCHIVE, docids=ids, load_annotations=False,
                            load_ocr=False, cache_images=CachingConfig.OFF)
        print(f'Scored 0/{len(ids)} tuning invoices.', flush=True)
        for index, document in enumerate(documents, 1):
            docid = document.docid
            record = validate_extraction(read(window / 'extractions' / f'{docid}.json'))
            with archive.open(f'pdfs/{docid}.pdf') as pdf:
                pdf_digest = file_digest(pdf, 'sha256').hexdigest()
            ocr_digest = sha256(archive.read(f'ocr/{docid}.json')).hexdigest()
            method = record['method']
            if (
                method['name'] != 'layoutlmv3' or method['configuration_id'] != RECONCILED_CONFIGURATION
                or method['model_revision'] != f"sha256:{training['checkpoint_sha256']}"
                or method['ocr']['revision'] != OCR_REVISION or method['ocr']['input_sha256'] != ocr_digest
                or record['document']['source_sha256'] != pdf_digest
            ):
                raise ValueError('A saved prediction differs from the expected checkpoint or source.')
            scorer.add(evaluation_view(record, KILE_CUTOFF, LIR_CUTOFF), document)
            if index % 10 == 0 or index == len(ids):
                print(f'Scored {index}/{len(ids)} tuning invoices.', flush=True)

    report, _, _ = scorer.report()
    report['workload'] = {
        'split': 'tuning', 'smoke': args.smoke, 'documents': len(ids),
        'ids_sha256': sha256('\n'.join(ids).encode()).hexdigest(), 'archive_sha256': training['archive_sha256'],
        'configuration_id': RECONCILED_CONFIGURATION, 'overlap_tokens': DEFAULT_OVERLAP,
        'inference_threads': THREADS, 'cutoffs': {'KILE': KILE_CUTOFF, 'LIR': LIR_CUTOFF},
    }
    report['training_recipe'] = {name: training[name] for name in (
        'configuration_id', 'base_weights_sha256', 'seed', 'threads', 'device', 'batch_size',
        'optimizer', 'learning_rate', 'tag_weights', 'gradient_clip_norm', 'field_types', 'packages',
    )}
    report['updates'] = training['completed_steps']
    report['fitting_ids_sha256'] = sha256_file(checkpoint / 'fitting_ids.json')
    report['checkpoint_sha256'] = training['checkpoint_sha256']
    report['window_summary_sha256'] = sha256_file(summary_path)
    with TemporaryDirectory(dir=window) as temp:
        pending = Path(temp) / destination.name
        write_json(pending, report)
        pending.rename(destination)
    print(f'Private score: {destination.relative_to(ROOT)}')
    show(report)


def percent(value):
    return '—' if value is None else f'{value:.2%}'


def show(report):
    task = report['tasks']['LIR']
    print(f"{report['updates']} updates, {task['documents']} eligible tuning invoices")
    for name, metrics in [('LIR overall', task['metrics']), *task['by_field'].items()]:
        print(f"{name:32} F1 {percent(metrics['f1']):>7}  Precision {percent(metrics['precision']):>7}"
              f"  Recall {percent(metrics['recall']):>7}  TP {metrics['TP']}  FP {metrics['FP']}  FN {metrics['FN']}")


def compare(args):
    reports = sorted((read(path) for path in args.reports), key=lambda report: report['updates'])
    first = reports[0]
    if len({report['checkpoint_sha256'] for report in reports}) != len(reports) or any(
        report['workload'] != first['workload'] or report['training_recipe'] != first['training_recipe']
        or report['scorer_version'] != first['scorer_version'] for report in reports
    ):
        raise ValueError('Compare distinct checkpoints with identical recipes and scoring workloads.')
    for report in reports:
        show(report)
    if not first['workload']['smoke']:
        scores = [report for report in reports if report['tasks']['LIR']['metrics']['f1'] is not None]
        best = max(scores, key=lambda report: (report['tasks']['LIR']['metrics']['f1'], -report['updates']))
        print(f"Best development F1 among these checkpoints: {best['updates']} updates.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)
    for name, action in [('predict', predict), ('score', score)]:
        task = commands.add_parser(name)
        task.add_argument('--checkpoint', type=Path, required=True)
        task.add_argument('--smoke', action='store_true')
        if name == 'score':
            task.add_argument('--window-run', type=Path, required=True)
        task.set_defaults(action=action)
    comparison = commands.add_parser('compare')
    comparison.add_argument('reports', nargs='+', type=Path)
    comparison.set_defaults(action=compare)
    args = parser.parse_args()
    try:
        args.action(args)
    except (OSError, ValueError) as error:
        parser.exit(1, f'{error}\n')


if __name__ == '__main__':
    main()
