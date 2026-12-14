"""Export automatic app extractions for the InvoiceParser Pro benchmark."""
import argparse
from datetime import date
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from subprocess import CalledProcessError, check_output
from time import monotonic
from types import SimpleNamespace

from .corpus import MEDIA_TYPES, verified_bytes
from .scoring import decimal


HEADER_FIELDS = {
    'vendor_name': ('vendor_name',),
    'invoice_number': ('document_id', 'printed_invoice_number'),
    'currency': ('invoice_currency', 'currency_code_amount_due', 'printed_currency', 'printed_currency_code'),
    'subtotal': ('amount_total_net', 'printed_subtotal', 'printed_sub_total', 'printed_total_exclusive'),
    'tax': ('amount_total_tax', 'printed_total_tax', 'printed_total_vat', 'printed_tax', 'printed_vat',
            'printed_sales_tax', 'printed_gst'),
    'total_amount': ('amount_total_gross', 'printed_grand_total', 'printed_invoice_total', 'printed_total',
                     'printed_total_including_tax', 'amount_due'),
}


def field_value(fields, labels):
    for label in labels:
        values = {field.get('printedValue', field['value']) for field in fields
                  if field['label'] == label and field['value'].strip()}
        if values:
            return values.pop() if len(values) == 1 else None
    return None


def amount(value):
    credit = re.search(r'\s+CR$', value, re.I) if value else None
    number = decimal(value[:credit.start()] if credit else value)
    if number is None:
        return None
    return float(-abs(number) if credit else number)


def export_record(record):
    header = record['headerFields']
    prediction = {key: field_value(header, labels) for key, labels in HEADER_FIELDS.items()}
    currency = (prediction['currency'] or '').strip().upper()
    prediction['currency'] = currency if re.fullmatch(r'[A-Z]{3}', currency) else {'€': 'EUR', '£': 'GBP'}.get(currency)
    for key, label in (('invoice_date', 'date_issue'), ('due_date', 'date_due')):
        dates = {field['isoDate'] for field in header if field['label'] == label and field.get('isoDate')}
        prediction[key] = dates.pop() if len(dates) == 1 else None
    for key in ('subtotal', 'tax', 'total_amount'):
        prediction[key] = amount(prediction[key])

    prediction['line_items'] = [
        {'description': field_value(row['fields'], ('line_item_description',)) or '',
         'amount': amount(field_value(row['fields'], ('line_item_amount_gross', 'line_item_amount_net')))}
        for row in record['lineItems']
    ]
    # There is no document classifier or discrepancy flag in the app output.
    return prediction


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--corpus', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--doc-id', action='append')
    parser.add_argument('--audit-amounts', action='store_true', help='trace gold amounts through the model pipeline')
    parser.add_argument('--resolve-amount-columns', action='store_true', help='test printed columns on conflicting model amounts')
    parser.add_argument('--resolve-quantity-amount-conflicts', action='store_true',
                        help='also remove amount candidates in the printed quantity column')
    parser.add_argument('--recover-split-amounts', action='store_true',
                        help='complete anchored line totals split across OCR words')
    args = parser.parse_args()
    if args.output.exists():
        parser.error('Choose a new output file.')
    manifest = (args.corpus / 'manifest.json').read_bytes()
    files = {item['doc_id']: item for item in json.loads(manifest)['documents']}
    ids = list(dict.fromkeys(args.doc_id)) if args.doc_id else list(files)
    if set(ids) - files.keys():
        parser.error('Every requested document must appear in the manifest.')

    from services.extraction.pipeline import configured_extractor
    from services.extraction.ocr import ExtractionDeadline, InvalidDocument, read_upload
    from services.extraction.worker import JOB_TIMEOUT_SECONDS, extract_upload

    pipeline = os.environ.get('EXTRACTION_PIPELINE', 'ocr-rules')
    resolve_columns = args.resolve_amount_columns or args.resolve_quantity_amount_conflicts
    use_ocr_postprocessing = resolve_columns or args.recover_split_amounts
    if (args.audit_amounts or use_ocr_postprocessing) and pipeline != 'layoutlmv3':
        parser.error('Amount auditing and column resolution require the LayoutLMv3 pipeline.')
    audit_path = args.output.with_name(f'{args.output.stem}-amount-audit.json')
    if args.audit_amounts and audit_path.exists():
        parser.error('Choose a new amount audit output file.')
    extractor = configured_extractor(os.environ)
    revision = check_output(['tesseract', '--version'], text=True).splitlines()[0]
    predictions = {}
    failures = {}
    audits = {}
    audit_failures = {}
    column_resolution = {}
    split_recovery = {}
    if resolve_columns:
        from .model_amount_columns import resolve_model_amount_columns
    if args.recover_split_amounts:
        from .split_model_amounts import recover_split_model_amounts
    if args.audit_amounts:
        from .amount_audit import amount_audit

    for index, doc_id in enumerate(ids, 1):
        item = files[doc_id]
        path = args.corpus / item['file']
        content = verified_bytes(path, item['sha256'])
        started = monotonic()
        job = SimpleNamespace(id=doc_id, content=content, sha256=item['sha256'].lower(),
                              media_type=MEDIA_TYPES[path.suffix.lower()])
        try:
            raw, record = extract_upload(job, started + JOB_TIMEOUT_SECONDS, revision, extractor)
            if use_ocr_postprocessing:
                ocr = read_upload(job.content, job.media_type, monotonic() + JOB_TIMEOUT_SECONDS)
                if ocr.input_sha256 != raw['method']['ocr']['input_sha256']:
                    raise ValueError(f'OCR did not match the inference input for {doc_id}.')
            if args.recover_split_amounts:
                record, split_recovery[doc_id] = recover_split_model_amounts(record, ocr)
            if resolve_columns:
                record, column_resolution[doc_id] = resolve_model_amount_columns(
                    record, ocr, include_quantity=args.resolve_quantity_amount_conflicts,
                )
            predictions[doc_id] = export_record(record)
        except (ExtractionDeadline, InvalidDocument, CalledProcessError) as error:
            predictions[doc_id] = None
            failures[doc_id] = type(error).__name__
        else:
            if args.audit_amounts and 'line_items' in item['expected']['scored']:
                try:
                    if not use_ocr_postprocessing:
                        ocr = read_upload(job.content, job.media_type, monotonic() + JOB_TIMEOUT_SECONDS)
                except (ExtractionDeadline, InvalidDocument, CalledProcessError) as error:
                    audit_failures[doc_id] = type(error).__name__
                else:
                    if ocr.input_sha256 != raw['method']['ocr']['input_sha256']:
                        raise ValueError(f'OCR did not match the inference input for {doc_id}.')
                    audits[doc_id] = amount_audit(item['expected'], ocr, raw, predictions[doc_id], amount)
        status = failures.get(doc_id, 'exported')
        print(f'[{index}/{len(ids)}] {doc_id}: {status} ({monotonic() - started:.1f}s)', flush=True)

    name = 'OCR + LayoutLMv3' if pipeline == 'layoutlmv3' else 'OCR + rules'
    if resolve_columns:
        name += ' + amount-column resolution'
    if args.resolve_quantity_amount_conflicts:
        name += ' including quantity'
    if args.recover_split_amounts:
        name += ' + split-amount recovery'
    report = {'system': f'Invoice workspace {name} ({revision})', 'run_date': date.today().isoformat(),
              'pipeline': pipeline, 'checkpoint_revision': getattr(extractor, 'revision', None),
              'notes': 'Automatic extraction. No manual corrections, document classifier or discrepancy flags.',
              'manifest_sha256': sha256(manifest).hexdigest(), 'failures': failures, 'documents': predictions}
    if resolve_columns:
        report['amount_column_resolution_rows'] = column_resolution
        report['amount_column_resolution_mode'] = (
            'price-and-quantity' if args.resolve_quantity_amount_conflicts else 'price'
        )
    if args.recover_split_amounts:
        report['split_amount_recovery_rows'] = split_recovery
    with args.output.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write('\n')
    if args.audit_amounts:
        with audit_path.open('x', encoding='utf-8') as stream:
            json.dump({'manifest_sha256': report['manifest_sha256'], 'checkpoint_revision': report['checkpoint_revision'],
                       'audit_failures': audit_failures, 'documents': audits}, stream, indent=2)
            stream.write('\n')


if __name__ == '__main__':
    main()
