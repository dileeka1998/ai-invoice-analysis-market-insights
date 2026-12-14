"""Apply the benchmark amount helpers to a copy of DocILE LIR predictions."""
from collections import defaultdict

from contracts.docile_adapter import to_docile
from research.data.invoice_labels import AMOUNT, LINE_ITEM_LABELS

from .invoice_benchmark.model_amount_columns import resolve_model_amount_columns
from .invoice_benchmark.split_model_amounts import recover_split_model_amounts


def recover_docile_amounts(predictions, ocr):
    """Keep row identities and original OCR coordinates while recovering amounts."""
    grouped = defaultdict(list)
    excluded = {field['line_item_id'] for field in predictions
                if field['fieldtype'] == AMOUNT and field.get('use_only_for_ap')}
    for index, field in enumerate(predictions):
        row = field['line_item_id']
        if row in excluded:
            continue
        grouped[row].append({
            'id': index, 'label': field['fieldtype'], 'value': field['text'] or '',
            'source': {'pageIndex': field['page'], 'bbox': field['bbox']},
        })
    record = {'lineItems': [{'id': row, 'fields': fields} for row, fields in grouped.items()]}
    record, split_count = recover_split_model_amounts(record, ocr)
    record, column_count = resolve_model_amount_columns(record, ocr, include_quantity=True)
    retained = {field['id']: field for row in record['lineItems'] for field in row['fields']}

    recovered = []
    for index, annotation in enumerate(predictions):
        if annotation['line_item_id'] in excluded:
            recovered.append(annotation)
        elif index in retained:
            field = retained[index]
            if field['label'] == AMOUNT and (
                    field['source']['bbox'] != annotation['bbox'] or field['value'] != (annotation['text'] or '')):
                annotation = {**annotation, 'text': field['value'], 'bbox': list(field['source']['bbox'])}
            recovered.append(annotation)
    return recovered, {'split_amount_rows': split_count, 'resolved_amount_rows': column_count}


def to_docile_recovered_lir(record, ocr):
    """Export a validated model record through the existing DocILE adapter."""
    if record['method']['name'] != 'layoutlmv3' or record['method']['ocr']['input_sha256'] != ocr.input_sha256:
        raise ValueError('Expected a LayoutLMv3 record and the same cached OCR input.')
    docid = record['document']['document_id']
    fields = [field for field in to_docile(record, 'LIR')[docid] if field['fieldtype'] in LINE_ITEM_LABELS]
    predictions, stats = recover_docile_amounts(fields, ocr)
    return {docid: predictions}, stats
