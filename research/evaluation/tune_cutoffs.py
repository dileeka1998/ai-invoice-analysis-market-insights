"""Select fixed KILE and LIR confidence cutoffs using saved tuning predictions."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from contracts.validate import validate_extraction
from research.baseline.run_invoice_baseline import tuning_ids
from research.data.prepare_docile_pilot import ROOT, write_json
from research.data.shared_ocr import PREPARATION
from research.evaluation.prediction_policy import evaluation_view
from research.model.predict_windowed import RECONCILED_CONFIGURATION
from research.model.train_invoice_model import ARCHIVE, sha256_file, verify_archive

CANDIDATES = (0.0, 0.50, 0.60, 0.70, 0.80)
PRIVATE_ROOT = ROOT / '.local-runs'


def checked_run(path: Path, parent: str) -> Path:
    path = path.resolve()
    if path.parent != (PRIVATE_ROOT / parent).resolve() or not path.is_dir():
        raise ValueError(f'Expected a local {parent} run directory.')
    return path


def tune(run: Path) -> tuple[Path, dict]:
    from docile.dataset import CachingConfig, Dataset

    from research.evaluation.score_development import DevelopmentScorer

    summary = json.loads((run / 'summary.json').read_bytes())
    if (
        summary['split'] != 'tuning' or summary['configuration_id'] != RECONCILED_CONFIGURATION
        or summary['archive_sha256'] != verify_archive()
        or summary['overlap_tokens'] != 64 or summary['max_model_tokens'] != 512
    ):
        raise ValueError('The cutoff sweep requires the recorded windowed tuning configuration.')

    destination = run / 'cutoff-sweep.json'
    if destination.exists():
        raise ValueError('The cutoff sweep already exists for this run.')
    scorers = {cutoff: DevelopmentScorer() for cutoff in CANDIDATES}
    ids = summary['source_document_ids']
    with ZipFile(ARCHIVE) as archive:
        if not ids or len(ids) != len(set(ids)) or not set(ids) <= set(tuning_ids(PREPARATION, archive)):
            raise ValueError('All cutoff-sweep invoices must come from tuning.')
        documents = Dataset(
            'eval01-cutoffs', ARCHIVE, docids=sorted(ids), load_annotations=False,
            load_ocr=False, cache_images=CachingConfig.OFF,
        )
        for document in documents:
            record = validate_extraction(json.loads((run / 'extractions' / f'{document.docid}.json').read_bytes()))
            method = record['method']
            if (method['name'] != 'layoutlmv3' or method['configuration_id'] != RECONCILED_CONFIGURATION
                    or method['model_revision'] != f"sha256:{summary['checkpoint_sha256']}"):
                raise ValueError('An extraction does not match the recorded cutoff-sweep checkpoint.')
            with document:
                for cutoff, scorer in scorers.items():
                    scorer.add(evaluation_view(record, cutoff, cutoff), document)
    scores = []
    for cutoff, scorer in scorers.items():
        report, _, _ = scorer.report()
        scores.append({
            'cutoff': cutoff,
            'tasks': {task: {'documents': row['documents'], **row['metrics']} for task, row in report['tasks'].items()},
        })
    chosen = {}
    for task in ('KILE', 'LIR'):
        if any(item['tasks'][task]['f1'] is None for item in scores):
            raise ValueError(f'The tuning sample lacks {task} gold support.')
        best = max(scores, key=lambda item: (item['tasks'][task]['f1'], -item['cutoff']))
        chosen[task] = best['cutoff']
    report = {
        'dataset': 'tuning', 'documents': len(ids), 'checkpoint_sha256': summary['checkpoint_sha256'],
        'window_run_sha256': sha256_file(run / 'summary.json'), 'candidates': scores, 'selected': chosen,
        'selection_rule': 'highest task micro-F1, then lowest cutoff',
    }
    with TemporaryDirectory(dir=run) as temporary:
        pending = Path(temporary) / 'cutoff-sweep.json'
        write_json(pending, report)
        pending.rename(destination)
    return destination, report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--window-run', type=Path, required=True)
    args = parser.parse_args()
    destination, report = tune(checked_run(args.window_run, 'model04'))
    print(f'Private sweep: {destination.relative_to(ROOT)}')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
