"""Run the combined baseline on the fitting pilot or the development tuning split."""
from __future__ import annotations

import argparse
from contextlib import ExitStack
import hashlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from uuid import uuid4
from zipfile import BadZipFile, ZipFile

from research.baseline.header_rules import extract_headers
from research.baseline.line_item_rules import extract_line_items
from research.baseline.run_header_baseline import build_record
from research.data.audit_docile_splits import DOCILE, MANIFESTS, read_ids
from research.data.prepare_docile_pilot import ROOT, write_json
from research.data.shared_ocr import PREPARATION, decode_ocr, fitting_pilot_ids

RULES_REVISION = 'base02-invoice-rules-v1'
ARCHIVE = DOCILE / 'annotated-trainval.zip'


def development_ids(preparation: Path, archive: ZipFile) -> tuple[list[str], list[str]]:
    ids = {
        split: read_ids((preparation / 'manifests' / f'{MANIFESTS[split]}.json').read_bytes(), split)
        for split in ('released', 'reserved', 'eligible', 'fitting', 'tuning', 'pilot')
    }
    released = read_ids(archive.read('train.json'), 'archive training IDs')
    reserved = read_ids(archive.read('val.json'), 'archive reserved IDs')
    if ids['released'] != released or ids['reserved'] != reserved or released & reserved:
        raise ValueError('The preparation does not match the archived split lists.')
    if (
        not ids['eligible'] <= released or ids['fitting'] | ids['tuning'] != ids['eligible']
        or ids['fitting'] & ids['tuning'] or not ids['pilot'] <= ids['fitting']
    ):
        raise ValueError('Tuning must contain only eligible released training IDs outside fitting and the pilot.')
    return sorted(ids['fitting']), sorted(ids['tuning'])


def tuning_ids(preparation: Path, archive: ZipFile) -> list[str]:
    return development_ids(preparation, archive)[1]


def extract_document(document_id: str, run_id: str, pdf, ocr_payload: bytes) -> dict:
    ocr = decode_ocr(ocr_payload)
    source_hash = hashlib.file_digest(pdf, 'sha256').hexdigest()
    return build_record(
        document_id, run_id, source_hash, ocr, extract_headers(ocr),
        extract_line_items(ocr), RULES_REVISION,
    )


def run(split: str, preparation: Path, archive_path: Path, output: Path) -> tuple[Path, dict]:
    batch_id = f'base02-{uuid4().hex}'
    destination = output / batch_id
    summary = {
        'configuration_id': RULES_REVISION, 'split': split, 'documents': 0, 'pages': 0,
        'documents_with_headers': 0, 'documents_with_line_items': 0,
        'line_items': 0, 'line_item_fields': 0, 'validated_records': 0,
    }
    output.mkdir(parents=True, exist_ok=True)
    with ExitStack() as stack:
        scorer = None
        if split == 'tuning':
            from docile.dataset import CachingConfig, Dataset
            from research.evaluation.score_development import DevelopmentScorer

            archive = stack.enter_context(ZipFile(archive_path))
            ids = tuning_ids(preparation, archive)
            documents = Dataset(
                'base02-tuning', archive_path, docids=ids, load_annotations=False,
                load_ocr=False, cache_images=CachingConfig.OFF,
            )
            scorer = DevelopmentScorer()
            with archive_path.open('rb') as stream:
                summary['archive_sha256'] = hashlib.file_digest(stream, 'sha256').hexdigest()
        elif split == 'pilot':
            ids = fitting_pilot_ids(preparation)
            pilot = preparation / 'pilot'
        else:
            raise ValueError('Choose the fitting pilot or tuning split.')

        summary['documents'] = len(ids)
        summary['document_ids_sha256'] = hashlib.sha256('\n'.join(ids).encode()).hexdigest()
        temporary = stack.enter_context(TemporaryDirectory(dir=output))
        staged = Path(temporary) / 'run'
        for index, document_id in enumerate(ids):
            run_id = f'{batch_id}-{index}'
            if scorer is None:
                with (pilot / 'pdfs' / f'{document_id}.pdf').open('rb') as pdf:
                    ocr = (pilot / 'ocr' / f'{document_id}.json').read_bytes()
                    record = extract_document(document_id, run_id, pdf, ocr)
            else:
                with archive.open(f'pdfs/{document_id}.pdf') as pdf:
                    ocr = archive.read(f'ocr/{document_id}.json')
                    record = extract_document(document_id, run_id, pdf, ocr)
                scorer.add(record, documents[index])
                if (index + 1) % 100 == 0:
                    print(f'Processed {index + 1}/{len(ids)} tuning invoices.', file=sys.stderr, flush=True)
            rows = record['predictions']['line_items']
            summary['pages'] += record['document']['page_count']
            summary['documents_with_headers'] += bool(record['predictions']['header_fields'])
            summary['documents_with_line_items'] += bool(rows)
            summary['line_items'] += len(rows)
            summary['line_item_fields'] += sum(len(row['fields']) for row in rows)
            summary['validated_records'] += 1
            write_json(staged / 'extractions' / f'{document_id}.json', record)

        if scorer is not None:
            report, per_document, examples = scorer.report()
            write_json(staged / 'scores.json', report)
            write_json(staged / 'counts_by_document.json', per_document)
            write_json(staged / 'failure_examples.json', examples)
            summary['development_scores'] = {task: data['metrics'] for task, data in report['tasks'].items()}
        write_json(staged / 'summary.json', summary)
        staged.rename(destination)
    return destination, summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--split', choices=('pilot', 'tuning'), default='pilot')
    args = parser.parse_args()
    try:
        destination, summary = run(args.split, PREPARATION, ARCHIVE, ROOT / '.local-runs/base02')
    except (BadZipFile, ImportError, KeyError, OSError, ValueError) as error:
        parser.exit(1, f'Baseline run failed ({type(error).__name__}). Check the scoring environment and local data.\n')
    print(f'Private run artifacts: {destination.relative_to(ROOT)}')
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
