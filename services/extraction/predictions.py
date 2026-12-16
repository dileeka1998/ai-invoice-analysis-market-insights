"""Build an application extraction result and its initial read-only record."""
from datetime import datetime, timezone

from contracts.validate import validate_extraction
from research.baseline.header_rules import extract_headers
from research.baseline.line_item_rules import extract_line_items
from research.baseline.run_invoice_baseline import RULES_REVISION
from research.data.shared_ocr import SharedOCR

from .bilingual_tables import bilingual_rows
from .financial_headers import recover_financial_headers
from .invoice_dates import normalize_extracted_dates, recover_invoice_dates
from .labeled_fields import EMAIL_ADDRESS, discovered_fields, separate_header_columns
from .ocr import read_upload
from .printed_amounts import printed_amounts
from .printed_labels import printed_labels


def extract(job, deadline: float, ocr_revision: str, *, ocr: SharedOCR | None = None) -> dict:
    if ocr is None:
        ocr = read_upload(job.content, job.media_type, deadline)
    headers = extract_headers(ocr)
    items = extract_line_items(ocr)
    return extraction_result(job, ocr_revision, ocr, headers, items)


def extraction_result(job, ocr_revision, ocr, headers, items, *, method=None):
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
            **(method or {}),
            'ocr': {'engine': 'Tesseract (eng)', 'revision': ocr_revision, 'input_sha256': ocr.input_sha256},
        },
        'processing': {'status': 'completed', 'errors': [], 'warnings': warnings},
        'predictions': {'header_fields': headers, 'line_items': items},
    })


def _field(prediction: dict, captions: dict[str, str], amounts: dict[str, str]) -> dict:
    source = prediction['source']
    caption = captions.get(prediction['field_id'])
    amount = amounts.get(prediction['field_id'])
    return {
        'id': prediction['field_id'], 'label': prediction['fieldtype'], 'value': prediction['text'],
        'source': {'pageIndex': source['page_index'], 'bbox': source['bbox']},
        **({'confidence': prediction['confidence']} if 'confidence' in prediction else {}),
        **({'printedLabel': caption} if caption else {}),
        **({'printedValue': amount} if amount else {}),
    }


def initial_record(raw: dict, ocr: SharedOCR | None = None) -> dict:
    predictions = raw['predictions']
    header_ocr = ocr
    bilingual_captions = {}
    if ocr is not None and raw['method']['name'] == 'ocr_rules' and not predictions['line_items']:
        recovered, bilingual_captions = bilingual_rows(ocr)
        if recovered:
            header_ocr = separate_header_columns(ocr)
            separated = {field['fieldtype']: field for field in extract_headers(header_ocr)}
            original = {field['fieldtype']: field for field in predictions['header_fields']}
            vendor = separated.get('vendor_name')
            if vendor and 'vendor_name' in original and original['vendor_name']['text'].startswith(vendor['text'] + ' '):
                original['vendor_name'] = vendor
            if 'amount_total_gross' in separated:
                original.setdefault('amount_total_gross', separated['amount_total_gross'])
            predictions = {'header_fields': list(original.values()), 'line_items': recovered}
    captions = printed_labels(predictions, header_ocr) if header_ocr is not None else {}
    captions.update(bilingual_captions)
    amounts = printed_amounts(predictions, ocr) if ocr is not None else {}
    headers = [_field(field, captions, amounts) for field in predictions['header_fields'] if not field['use_only_for_ap']]
    line_items = [
        {
            'id': row['line_item_id'],
            'fields': [_field(field, captions, amounts) for field in row['fields'] if not field['use_only_for_ap']],
        }
        for row in predictions['line_items']
    ]
    if header_ocr is not None:
        headers = [
            field for field in headers
            if not (field['label'] == 'vendor_name' and 'printedLabel' not in field
                    and EMAIL_ADDRESS.fullmatch(field['value']))
        ]
        if raw['method']['name'] in ('ocr_rules', 'ensemble'):
            headers.extend(recover_financial_headers(header_ocr, headers, line_items))
            headers = recover_invoice_dates(header_ocr, headers)
        headers.extend(discovered_fields(header_ocr, headers, line_items))
        if raw['method']['name'] == 'layoutlmv3':
            headers = normalize_extracted_dates(header_ocr, headers)
    return {
        'jobId': raw['document']['document_id'],
        'pipeline': raw['method']['name'].replace('_', '-'),
        'pageCount': raw['document']['page_count'],
        'headerFields': headers,
        'lineItems': line_items,
    }
