"""Run the header baseline on the locally prepared fitting pilot."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from contracts.validate import ContractError, validate_extraction
from research.baseline.header_rules import HEADER_LABELS, extract_headers
from research.data.prepare_docile_pilot import ROOT, write_json
from research.data.shared_ocr import OCR_ENGINE, OCR_REVISION, PREPARATION, SharedOCR, fitting_pilot_ids, load_ocr

RULES_REVISION = 'base01-header-rules-v1'


def extract_pdf(document_id: str, pdf_path: Path, ocr_path: Path, run_id: str) -> dict:
    """Build a contract result from a PDF and its matching cached OCR artifact."""
    ocr = load_ocr(ocr_path)
    fields = extract_headers(ocr)
    with pdf_path.open('rb') as stream:
        source_hash = hashlib.file_digest(stream, 'sha256').hexdigest()
    return build_record(document_id, run_id, source_hash, ocr, fields, [], RULES_REVISION)


def build_record(document_id: str, run_id: str, source_hash: str, ocr: SharedOCR,
                 headers: list[dict], line_items: list[dict], rules_revision: str) -> dict:
    page_count = len(ocr.pages)
    warnings = []
    if not headers and not line_items:
        warnings.append({
            'code': 'NO_FIELDS_FOUND', 'page_index': None,
            'message': 'No supported invoice fields met the rules.',
        })
    return validate_extraction({
        'schema_version': '0.1.0', 'kind': 'extraction_result',
        'run_id': run_id, 'created_at': datetime.now(timezone.utc).isoformat(),
        'data_origin': 'docile', 'label_namespace': 'docile',
        'document': {
            'document_id': document_id, 'source_sha256': source_hash,
            'media_type': 'application/pdf', 'page_count': page_count,
            'pages': [{'page_index': page, 'status': 'completed'} for page in range(page_count)],
        },
        'method': {
            'name': 'ocr_rules', 'version': '1',
            'configuration_id': rules_revision, 'rules_revision': rules_revision, 'model_revision': None,
            'ocr': {'engine': OCR_ENGINE, 'revision': OCR_REVISION, 'input_sha256': ocr.input_sha256},
        },
        'processing': {'status': 'completed', 'errors': [], 'warnings': warnings},
        'predictions': {'header_fields': headers, 'line_items': line_items},
    })


def run_pilot(preparation: Path) -> tuple[Path, dict]:
    ids = fitting_pilot_ids(preparation)
    pilot = preparation / 'pilot'
    output = ROOT / '.local-runs' / 'base01'
    output.mkdir(parents=True, exist_ok=True)
    batch_id = f'base01-{uuid4().hex}'
    destination = output / batch_id
    counts = Counter(dict.fromkeys(HEADER_LABELS, 0))
    summary = {
        'configuration_id': RULES_REVISION, 'pilot_documents': len(ids), 'pages': 0,
        'documents_with_predictions': 0, 'validated_records': 0,
        'documents_with_prediction_by_label': counts,
    }
    with TemporaryDirectory(dir=output) as temporary:
        staged = Path(temporary) / 'pilot'
        for index, doc in enumerate(ids):
            record = extract_pdf(
                doc, pilot / 'pdfs' / f'{doc}.pdf', pilot / 'ocr' / f'{doc}.json',
                f'{batch_id}-{index}',
            )
            fields = record['predictions']['header_fields']
            summary['pages'] += record['document']['page_count']
            summary['documents_with_predictions'] += bool(fields)
            summary['validated_records'] += 1
            counts.update({field['fieldtype'] for field in fields})
            write_json(staged / 'extractions' / f'{doc}.json', record)
        write_json(staged / 'summary.json', summary)
        staged.rename(destination)
    return destination, summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    try:
        destination, summary = run_pilot(PREPARATION)
    except (ContractError, KeyError, OSError, ValueError) as error:
        parser.exit(1, f'Header baseline failed ({type(error).__name__}). Check the local pilot preparation.\n')
    print(f'Private run artifacts: {destination.relative_to(ROOT)}')
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
