"""Build an application extraction result and its initial read-only record."""
from datetime import datetime, timezone

from contracts.validate import validate_extraction
from research.baseline.header_rules import extract_headers
from research.baseline.line_item_rules import extract_line_items
from research.baseline.run_invoice_baseline import RULES_REVISION

from .ocr import read_upload


def extract(job, deadline: float, ocr_revision: str) -> dict:
    ocr = read_upload(job.content, job.media_type, deadline)
    headers = extract_headers(ocr)
    items = extract_line_items(ocr)
    warnings = [] if headers or items else [{
        'code': 'NO_FIELDS_FOUND', 'page_index': None, 'message': 'No supported invoice fields were found.',
    }]
    return validate_extraction({
        'schema_version': '0.1.0', 'kind': 'extraction_result',
        'run_id': job.id, 'created_at': datetime.now(timezone.utc).isoformat(),
        'data_origin': 'user_upload', 'label_namespace': 'docile',
        'document': {
            'document_id': job.id, 'source_sha256': job.sha256, 'media_type': job.media_type,
            'page_count': len(ocr.pages),
            'pages': [{'page_index': index, 'status': 'completed'} for index in range(len(ocr.pages))],
        },
        'method': {
            'name': 'ocr_rules', 'version': '1', 'configuration_id': 'app03-tesseract-rules-v1',
            'rules_revision': RULES_REVISION, 'model_revision': None,
            'ocr': {'engine': 'Tesseract (eng)', 'revision': ocr_revision, 'input_sha256': ocr.input_sha256},
        },
        'processing': {'status': 'completed', 'errors': [], 'warnings': warnings},
        'predictions': {'header_fields': headers, 'line_items': items},
    })


def _field(prediction: dict) -> dict:
    source = prediction['source']
    return {
        'id': prediction['field_id'], 'label': prediction['fieldtype'], 'value': prediction['text'],
        'source': {'pageIndex': source['page_index'], 'bbox': source['bbox']},
    }


def initial_record(raw: dict) -> dict:
    predictions = raw['predictions']
    return {
        'jobId': raw['document']['document_id'],
        'pageCount': raw['document']['page_count'],
        'headerFields': [_field(field) for field in predictions['header_fields'] if not field['use_only_for_ap']],
        'lineItems': [
            {'id': row['line_item_id'], 'fields': [_field(field) for field in row['fields'] if not field['use_only_for_ap']]}
            for row in predictions['line_items']
        ],
    }
