"""Check the pinned DocILE scorer against fictional contract predictions."""
from copy import deepcopy
from importlib.metadata import version
import json
from math import isclose
from pathlib import Path

from docile.dataset import Field
from docile.evaluation.evaluate import compute_metrics
from docile.evaluation.line_item_matching import get_lir_matches
from docile.evaluation.pcc import PCC, PCCSet

from contracts.docile_adapter import to_docile
from contracts.validate import load_json

SCORER_VERSION = '0.3.5'
EXAMPLE = Path(__file__).resolve().parents[2] / 'contracts/examples/extraction.layoutlmv3.completed.json'


def fictional_rows():
    record = load_json(EXAMPLE)
    example_fields = record['predictions']['line_items'][0]['fields'][:2]
    rows = []
    for row_id, y, description in [(0, 0.30, 'Paper'), (1, 0.40, 'Folders')]:
        fields = []
        for template, x, text in zip(example_fields, (0.10, 0.55), (description, '5')):
            field = deepcopy(template)
            field['field_id'] = f"row-{row_id}-{field['fieldtype']}"
            field['text'] = text
            field['source'] = {'page_index': 0, 'bbox': [x, y, x + 0.08, y + 0.02]}
            fields.append(field)
        rows.append({'line_item_id': row_id, 'fields': fields})
    record['predictions']['line_items'] = rows
    return record


def as_docile_fields(record):
    raw_fields, = to_docile(record, 'LIR').values()
    return [Field.from_dict(field) for field in raw_fields]


def verify():
    installed = version('docile-benchmark')
    if installed != SCORER_VERSION:
        raise RuntimeError(f'Expected DocILE {SCORER_VERSION}, found {installed}.')
    record = fictional_rows()
    gold = as_docile_fields(record)
    centres = PCCSet([
        PCC((field.bbox.left + field.bbox.right) / 2,
            (field.bbox.top + field.bbox.bottom) / 2, field.page)
        for field in gold
    ])

    renumbered = deepcopy(record)
    for row in renumbered['predictions']['line_items']:
        row['line_item_id'] += 20
    wrong_row = deepcopy(record)
    first, second = (row['fields'] for row in wrong_row['predictions']['line_items'])
    first[1], second[1] = second[1], first[1]
    wrong_text = deepcopy(record)
    wrong_text['predictions']['line_items'][0]['fields'][0]['text'] = 'Wrong description'
    failed = load_json(EXAMPLE.with_name('extraction.failed.json'))

    scenarios = [
        ('correct', record, False, (4, 0, 0)),
        ('renumbered_rows', renumbered, False, (4, 0, 0)),
        ('wrong_row', wrong_row, False, (2, 2, 2)),
        ('wrong_text_localization', wrong_text, False, (4, 0, 0)),
        ('wrong_text_exact', wrong_text, True, (3, 1, 1)),
        ('failed_empty', failed, False, (0, 0, 4)),
    ]
    results = {}
    for name, prediction, exact_text, expected in scenarios:
        matching, _ = get_lir_matches(as_docile_fields(prediction), gold, centres, iou_threshold=1.0)
        if exact_text:
            matching = matching.filter(same_text=True)
        metrics = compute_metrics({'fictional': matching})
        counts = tuple(metrics[key] for key in ['TP', 'FP', 'FN'])
        tp, fp, fn = expected
        if counts != expected or not isclose(metrics['f1'], 2 * tp / (2 * tp + fp + fn)):
            raise RuntimeError(f'{name} produced unexpected scorer metrics: {metrics}')
        results[name] = {key: metrics[key] for key in ['TP', 'FP', 'FN', 'f1']}
    return results


if __name__ == '__main__':
    print(json.dumps(verify(), indent=2))
