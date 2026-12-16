"""Diagnose baseline and model row extraction on an already-scored synthetic pilot."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
from subprocess import check_output
from time import monotonic
from types import SimpleNamespace

from research.baseline.line_item_rules import find_table, visual_rows
from research.data.invoice_labels import AMOUNT, DESCRIPTION
from research.data.prepare_docile_pilot import write_json
from research.model.train_invoice_model import sha256_file
from services.extraction.layoutlmv3 import LayoutLMv3Extractor
from services.extraction.ocr import read_upload
from services.extraction.predictions import initial_record
from services.extraction.worker import JOB_TIMEOUT_SECONDS, extract_upload

from .corpus import MEDIA_TYPES, checked_path, read_json, verified_bytes
from .export_ipp import export_record
from .model_amount_columns import resolve_model_amount_columns
from .split_model_amounts import recover_split_model_amounts


def ocr_lines(ocr):
    lines = []
    for page, words in enumerate(ocr.pages):
        for row in visual_rows(words):
            table = find_table(row)
            lines.append({
                'page': page,
                'top': min(word.bbox[1] for word in row),
                'text': ' '.join(word.text for word in row),
                'table_heading': list(table.labels) if table is not None else None,
            })
    return lines


def model_rows(record):
    rows = []
    for row in record['lineItems']:
        fields = row['fields']
        exported, = export_record({'headerFields': [], 'lineItems': [row]})['line_items']
        rows.append({
            'id': row['id'],
            'has_description_prediction': any(field['label'] == DESCRIPTION for field in fields),
            'amount_candidates': [field.get('printedValue', field['value'])
                                  for field in fields if field['label'] == AMOUNT],
            'exported': exported,
            'fields': fields,
        })
    return rows


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--corpus', type=Path, required=True)
    parser.add_argument('--scored-run', type=Path, required=True)
    parser.add_argument('--checkpoint', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--doc-id', action='append', help='Trace specific invoices. Omit to trace the complete pilot.')
    args = parser.parse_args()
    if args.output.exists():
        parser.error('Choose a new trace report path.')
    manifest_path = args.corpus / 'manifest.json'
    manifest_hash = sha256_file(manifest_path)
    freeze = read_json(args.corpus / 'freeze.json')
    if freeze['manifest_sha256'] != manifest_hash:
        raise ValueError('Frozen pilot manifest fingerprint differs.')
    manifest = read_json(manifest_path)
    entries = {entry['doc_id']: entry for entry in manifest['documents']}
    ids = list(dict.fromkeys(args.doc_id)) if args.doc_id else list(entries)
    if set(ids) - entries.keys():
        parser.error('Every requested document must appear in the manifest.')
    reports = {pipeline: read_json(args.scored_run / f'{pipeline}-predictions.json')
               for pipeline in ('ocr-rules', 'layoutlmv3')}
    if any(report['manifest_sha256'] != manifest_hash or set(report['documents']) != set(entries)
           for report in reports.values()):
        raise ValueError('Expected both completed pilot exports for the frozen manifest.')
    revision = check_output(['tesseract', '--version'], text=True).splitlines()[0]
    if any(f'({revision})' not in report['system'] for report in reports.values()):
        raise ValueError('Tesseract version differs from the scored pilot.')
    extractor = LayoutLMv3Extractor(args.checkpoint)
    model_report = reports['layoutlmv3']
    if (model_report['checkpoint_revision'] != extractor.revision
            or model_report.get('amount_column_resolution_mode') != 'price-and-quantity'
            or 'split_amount_recovery_rows' not in model_report):
        raise ValueError('Model or post-processing configuration differs from the scored pilot.')
    documents = {}
    for doc_id in ids:
        item = entries[doc_id]
        path = checked_path(args.corpus / 'documents', Path(item['file']).name)
        content = verified_bytes(path, item['sha256'])
        job = SimpleNamespace(id=doc_id, content=content, media_type=MEDIA_TYPES[path.suffix],
                              sha256=item['sha256'])
        rule_raw, rule_record = extract_upload(job, monotonic() + JOB_TIMEOUT_SECONDS, revision)
        ocr = read_upload(content, job.media_type, monotonic() + JOB_TIMEOUT_SECONDS)
        if ocr.input_sha256 != rule_raw['method']['ocr']['input_sha256']:
            raise ValueError(f'OCR replay differs for {doc_id}.')
        model_raw = extractor(job, monotonic() + JOB_TIMEOUT_SECONDS, revision, ocr=ocr)
        model_record = initial_record(model_raw, ocr)
        model_record, split_rows = recover_split_model_amounts(model_record, ocr)
        model_record, resolved_rows = resolve_model_amount_columns(model_record, ocr, include_quantity=True)
        for pipeline, record in (('ocr-rules', rule_record), ('layoutlmv3', model_record)):
            if export_record(record) != reports[pipeline]['documents'][doc_id]:
                raise ValueError(f'{pipeline} replay differs from the saved export for {doc_id}.')
        rules_initial = len(rule_raw['predictions']['line_items'])
        rules_final = len(rule_record['lineItems'])
        lines = ocr_lines(ocr)
        rows = model_rows(model_record)
        documents[doc_id] = {
            'layout_family': item['base_id'],
            'ocr_sha256': ocr.input_sha256,
            'ocr_lines': lines,
            'expected_lines': item['expected']['lines'],
            'rules_raw_rows': rules_initial,
            'rules_final_rows': rules_final,
            'model_rows': rows,
            'recovered_split_amount_rows': split_rows,
            'resolved_conflicting_amount_rows': resolved_rows,
            'model_row_shapes': dict(Counter(
                ('description' if row['has_description_prediction'] else 'no description') +
                (' and amount' if row['exported']['amount'] is not None else ' and no amount')
                for row in rows
            )),
        }
        print(f'{doc_id}: {sum(line["table_heading"] is not None for line in lines)} OCR heading rows; '
              f'rules {rules_initial} -> {rules_final} rows; model {len(rows)} rows.', flush=True)
    write_json(args.output, {'scope': 'diagnosis of inspected pilot', 'manifest_sha256': manifest_hash,
                             'ocr_revision': revision, 'checkpoint_revision': extractor.revision,
                             'documents': documents})


if __name__ == '__main__':
    main()
