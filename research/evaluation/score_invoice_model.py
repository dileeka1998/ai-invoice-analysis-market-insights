"""Score MODEL-02's saved tuning predictions in the DocILE environment."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZipFile

from contracts.validate import validate_extraction
from research.baseline.run_invoice_baseline import tuning_ids
from research.data.audit_docile_splits import read_ids
from research.data.prepare_docile_pilot import ROOT, write_json
from research.data.shared_ocr import PREPARATION
from research.model.train_invoice_model import ARCHIVE, CONFIGURATION, private_run, verify_archive


def prediction_ids(prediction_dir: Path, tuning: list[str], expected_count: int) -> list[str]:
    ids = read_ids((prediction_dir / 'tuning_ids.json').read_bytes(), 'predicted tuning IDs')
    if not ids <= set(tuning):
        raise ValueError('Prediction IDs must stay in the tuning split.')
    files = {path.stem for path in (prediction_dir / 'extractions').glob('*.json')}
    if ids != files or len(ids) != expected_count:
        raise ValueError('Prediction files do not match their tuning manifest.')
    return sorted(ids)


def score(run_dir: Path) -> dict:
    from docile.dataset import CachingConfig, Dataset

    from research.evaluation.score_development import DevelopmentScorer

    output = run_dir / 'scoring'
    if output.exists():
        raise ValueError('This run already has a scoring report.')
    prediction_dir = run_dir / 'predictions'
    prediction_summary = json.loads((prediction_dir / 'summary.json').read_bytes())
    training = json.loads((run_dir / 'training.json').read_bytes())
    if (
        prediction_summary['split'] != 'tuning'
        or prediction_summary['configuration_id'] != CONFIGURATION
        or training['checkpoint_sha256'] != prediction_summary['checkpoint_sha256']
        or prediction_summary['archive_sha256'] != training['archive_sha256']
        or verify_archive() != prediction_summary['archive_sha256']
    ):
        raise ValueError('Scoring inputs differ from the recorded model or tuning run.')
    model_revision = f"sha256:{training['checkpoint_sha256']}"
    scorer = DevelopmentScorer()
    with ZipFile(ARCHIVE) as archive:
        ids = prediction_ids(prediction_dir, tuning_ids(PREPARATION, archive), prediction_summary['documents'])
        documents = Dataset(
            'model02-tuning', ARCHIVE, docids=ids, load_annotations=False,
            load_ocr=False, cache_images=CachingConfig.OFF,
        )
        for doc in documents:
            record = validate_extraction(json.loads(
                (prediction_dir / 'extractions' / f'{doc.docid}.json').read_bytes(),
            ))
            method = record['method']
            with archive.open(f'pdfs/{doc.docid}.pdf') as pdf:
                source_hash = hashlib.file_digest(pdf, 'sha256').hexdigest()
            ocr_hash = hashlib.sha256(archive.read(f'ocr/{doc.docid}.json')).hexdigest()
            if (
                method['name'] != 'layoutlmv3' or method['model_revision'] != model_revision
                or method['configuration_id'] != CONFIGURATION
                or record['document']['source_sha256'] != source_hash
                or method['ocr']['input_sha256'] != ocr_hash
            ):
                raise ValueError('A tuning extraction differs from the recorded model or source artifact.')
            scorer.add(record, doc)

    report, counts, examples = scorer.report()
    report['prediction_summary'] = prediction_summary
    with TemporaryDirectory(dir=run_dir) as temporary:
        staged = Path(temporary) / 'scoring'
        write_json(staged / 'scores.json', report)
        write_json(staged / 'counts_by_document.json', counts)
        write_json(staged / 'failure_examples.json', examples)
        staged.rename(output)
    return {
        'tasks': {task: {'documents': data['documents'], **data['metrics']} for task, data in report['tasks'].items()},
        'lir_documents_excluded_without_selected_gold': report['lir_documents_excluded_without_selected_gold'],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-dir', type=Path, required=True)
    args = parser.parse_args()
    try:
        run_dir = private_run(args.run_dir)
        result = score(run_dir)
    except (BadZipFile, ValueError, OSError, KeyError, ImportError, RuntimeError) as error:
        parser.exit(1, f'Model scoring failed ({type(error).__name__}): {error}\n')
    print(f'Private scores: {(run_dir / "scoring").relative_to(ROOT)}')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
