"""Apply a frozen evaluation operating point to a copy of an extraction record."""
from math import isfinite


def evaluation_view(record: dict, kile_minimum: float, lir_minimum: float) -> dict:
    for cutoff in (kile_minimum, lir_minimum):
        if not isfinite(cutoff) or not 0 <= cutoff <= 1:
            raise ValueError('Confidence cutoffs must be between zero and one.')

    def retain(field, cutoff):
        if cutoff == 0:
            return True
        confidence = field['confidence']
        if confidence['score_type'] != 'probability':
            raise ValueError('A probability cutoff requires probability scores.')
        return confidence['value'] >= cutoff

    predictions = record['predictions']
    headers = [field for field in predictions['header_fields'] if retain(field, kile_minimum)]
    rows = []
    for row in predictions['line_items']:
        fields = [field for field in row['fields'] if retain(field, lir_minimum)]
        if fields:
            rows.append({**row, 'fields': fields})
    processing = record['processing']
    if processing['status'] == 'completed' and not (headers or rows):
        if not any(warning['code'] == 'NO_FIELDS_FOUND' for warning in processing['warnings']):
            processing = {**processing, 'warnings': [
                *processing['warnings'],
                {'code': 'NO_FIELDS_FOUND', 'page_index': None,
                 'message': 'No predictions met the evaluation cutoffs.'},
            ]}
    return {**record, 'processing': processing, 'predictions': {'header_fields': headers, 'line_items': rows}}
