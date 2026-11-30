"""Convert original extraction predictions to DocILE's field-list representation."""
from copy import deepcopy
from .validate import ContractError, validate_extraction


def to_docile(extraction, task):
    """Return a document-ID mapping. Never accept or export user-corrected review data.

    This is a format adapter, not an implementation or validation of official scoring.
    Failed/unsupported results remain present with empty prediction lists.
    """
    validate_extraction(extraction)
    if task not in ('KILE', 'LIR'):
        raise ValueError('Task must be KILE or LIR.')
    if extraction['processing']['status'] not in ('completed', 'partial', 'failed', 'unsupported'):
        raise ContractError('Only terminal extraction results can be exported.')
    if task == 'KILE':
        rows = [(field, None) for field in extraction['predictions']['header_fields']]
    else:
        rows = [(field, row['line_item_id']) for row in extraction['predictions']['line_items'] for field in row['fields']]
    result = []
    for field, row in rows:
        item = {'fieldtype': field['fieldtype'], 'page': int(field['source']['page_index']),
                'bbox': deepcopy(field['source']['bbox']), 'text': field['text'],
                'score': field['confidence']['value'], 'use_only_for_ap': field['use_only_for_ap']}
        if task == 'LIR':
            item['line_item_id'] = int(row)
        result.append(item)
    return {extraction['document']['document_id']: result}
