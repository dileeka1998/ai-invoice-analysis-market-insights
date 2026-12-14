"""Export automatic app extractions for the InvoiceParser Pro benchmark."""
import argparse
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import re
from subprocess import CalledProcessError, check_output
from time import monotonic
from types import SimpleNamespace

from .corpus import MEDIA_TYPES, verified_bytes
from .scoring import date as normalize_date, decimal


HEADER_FIELDS = {
    'vendor_name': ('vendor_name',),
    'invoice_number': ('document_id', 'printed_invoice_number'),
    'invoice_date': ('date_issue', 'printed_invoice_date'),
    'due_date': ('date_due', 'printed_due_date'),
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
    for key in ('invoice_date', 'due_date'):
        value = prediction[key]
        parsed = normalize_date(value)
        prediction[key] = parsed.isoformat() if parsed else value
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
    args = parser.parse_args()
    if args.output.exists():
        parser.error('Choose a new output file.')
    manifest = (args.corpus / 'manifest.json').read_bytes()
    files = {item['doc_id']: item for item in json.loads(manifest)['documents']}
    ids = list(dict.fromkeys(args.doc_id)) if args.doc_id else list(files)
    if set(ids) - files.keys():
        parser.error('Every requested document must appear in the manifest.')

    from services.extraction.ocr import ExtractionDeadline, InvalidDocument
    from services.extraction.worker import JOB_TIMEOUT_SECONDS, extract_upload

    revision = check_output(['tesseract', '--version'], text=True).splitlines()[0]
    predictions = {}
    failures = {}
    for index, doc_id in enumerate(ids, 1):
        item = files[doc_id]
        path = args.corpus / item['file']
        content = verified_bytes(path, item['sha256'])
        started = monotonic()
        job = SimpleNamespace(id=doc_id, content=content, sha256=item['sha256'].lower(),
                              media_type=MEDIA_TYPES[path.suffix.lower()])
        try:
            _, record = extract_upload(job, started + JOB_TIMEOUT_SECONDS, revision)
            predictions[doc_id] = export_record(record)
        except (ExtractionDeadline, InvalidDocument, CalledProcessError) as error:
            predictions[doc_id] = None
            failures[doc_id] = type(error).__name__
        status = failures.get(doc_id, 'exported')
        print(f'[{index}/{len(ids)}] {doc_id}: {status} ({monotonic() - started:.1f}s)', flush=True)

    report = {'system': f'Invoice workspace OCR + rules ({revision})', 'run_date': date.today().isoformat(),
              'notes': 'Automatic extraction. No manual corrections, document classifier or discrepancy flags.',
              'manifest_sha256': sha256(manifest).hexdigest(), 'failures': failures, 'documents': predictions}
    with args.output.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write('\n')


if __name__ == '__main__':
    main()
