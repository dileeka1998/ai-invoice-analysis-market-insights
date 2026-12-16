"""Test same-line description repair on frozen DocILE validation predictions."""
from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path
from zipfile import ZipFile

from docile.dataset import BBox, CachingConfig, Dataset

from research.data.prepare_docile_pilot import write_json
from research.model.train_invoice_model import ARCHIVE, sha256_file
from tools.docile_organizer_finetune import DESCRIPTION
from tools.docile_organizer_reproduction import compare
from tools.docile_validation_row_study import validation_ids


MIN_VERTICAL_OVERLAP = .5
MAX_HORIZONTAL_GAP_IN_HEIGHTS = 1.0
MAX_RELATIVE_HORIZONTAL_OVERLAP = .25


def same_line(left, right):
    overlap = min(left.bottom, right.bottom) - max(left.top, right.top)
    return left.height > 0 and right.height > 0 and overlap >= MIN_VERTICAL_OVERLAP * min(left.height, right.height)


def single_line_row(fields):
    descriptions = [field for field in fields if field['fieldtype'] == DESCRIPTION]
    if len(descriptions) != 1 or any(field.get('use_only_for_ap') for field in fields):
        return None
    description = descriptions[0]
    bbox = BBox(*description['bbox'])
    if not all(field['page'] == description['page'] and same_line(bbox, BBox(*field['bbox'])) for field in fields):
        return None
    return description, bbox


def compatible(left, right, left_row, right_row):
    left_desc, left_bbox = left
    right_desc, right_bbox = right
    if left_desc['page'] != right_desc['page'] or not same_line(left_bbox, right_bbox):
        return False
    horizontal_gap = max(left_bbox.left, right_bbox.left) - min(left_bbox.right, right_bbox.right)
    if not (-MAX_RELATIVE_HORIZONTAL_OVERLAP * min(left_bbox.width, right_bbox.width)
            <= horizontal_gap <= MAX_HORIZONTAL_GAP_IN_HEIGHTS * max(left_bbox.height, right_bbox.height)):
        return False
    left_types = {field['fieldtype'] for field in left_row if field is not left_desc}
    right_types = {field['fieldtype'] for field in right_row if field is not right_desc}
    return not left_types & right_types


def repair_rows(fields):
    rows = {}
    for field in fields:
        rows.setdefault(field['line_item_id'], []).append(field)
    candidates = {row_id: single_line_row(row) for row_id, row in rows.items()}
    pairs = [
        (row_id, row_id + 1) for row_id, row in candidates.items()
        if row_id is not None and row is not None and candidates.get(row_id + 1) is not None
        and compatible(row, candidates[row_id + 1], rows[row_id], rows[row_id + 1])
    ]
    # Leave chains intact because the middle fragment has two plausible neighbors.
    degrees = Counter(row_id for pair in pairs for row_id in pair)
    replacements = {}
    removed = set()
    merged_rows = {}
    decisions = []
    for first, second in pairs:
        if degrees[first] != 1 or degrees[second] != 1:
            continue
        left, right = sorted((candidates[first], candidates[second]), key=lambda candidate: candidate[1].left)
        left_field, left_box = left
        right_field, right_box = right
        if not left_field.get('text') or not right_field.get('text'):
            continue
        scores = [field['score'] for field in (left_field, right_field) if field.get('score') is not None]
        main = candidates[first][0]
        replacements[id(main)] = {
            **main, 'bbox': left_box.union(right_box).to_tuple(),
            'text': f"{left_field['text']} {right_field['text']}",
            'score': sum(scores) / len(scores) if scores else None,
            'groups': list(dict.fromkeys([*(left_field.get('groups') or []), *(right_field.get('groups') or [])])),
        }
        removed.add(id(candidates[second][0]))
        merged_rows[second] = first
        decisions.append({'page': main['page'] + 1, 'kept_row': first, 'merged_row': second})
    repaired = []
    for field in fields:
        if id(field) in removed:
            continue
        row_id = field['line_item_id']
        if row_id in merged_rows:
            repaired.append({**field, 'line_item_id': merged_rows[row_id]})
        else:
            repaired.append(replacements.get(id(field), field))
    return repaired, decisions


def trial(run, output):
    if output.exists():
        raise ValueError('Choose a new report directory.')
    prediction_path = run / 'val_predictions_LIR.json'
    baseline = json.loads(prediction_path.read_bytes())
    baseline_report = json.loads((run / 'comparison.json').read_bytes())
    with ZipFile(ARCHIVE) as archive:
        ids = validation_ids(archive)
    if baseline.keys() != set(ids) or baseline_report['documents'] != len(ids):
        raise ValueError('Use saved organizer predictions covering all 500 validation invoices.')
    repaired, changes = {}, {}
    for docid in ids:
        repaired[docid], decisions = repair_rows(baseline[docid])
        if decisions:
            changes[docid] = decisions
    dataset = Dataset('row-grouping-trial', ARCHIVE, docids=ids, load_annotations=False,
                      load_ocr=False, cache_images=CachingConfig.OFF)
    scores = compare(dataset, repaired, baseline)
    original = scores.pop('released')
    adapted = scores.pop('inferred')
    if original != baseline_report['inferred']:
        raise ValueError('Recomputed baseline metrics differ from the saved organizer report.')
    report = {
        'scope': 'inspected DocILE validation, prediction-only row grouping trial',
        'documents': len(ids),
        'checkpoint_sha256': baseline_report['checkpoint_sha256'],
        'original_predictions_sha256': sha256_file(prediction_path),
        'thresholds': {'min_vertical_overlap': MIN_VERTICAL_OVERLAP,
                       'max_horizontal_gap_in_heights': MAX_HORIZONTAL_GAP_IN_HEIGHTS,
                       'max_relative_horizontal_overlap': MAX_RELATIVE_HORIZONTAL_OVERLAP},
        'baseline': original, 'repaired': adapted, 'descriptions': scores['descriptions'],
        'documents_changed': len(changes), 'rows_joined': sum(map(len, changes.values())),
    }
    output.mkdir(parents=True)
    write_json(output / 'repaired-predictions.json', repaired)
    write_json(output / 'row-joins.json', changes)
    write_json(output / 'comparison.json', report)
    print(json.dumps(report, indent=2))
    print(f'Row grouping report: {output / "comparison.json"}')


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--run', type=Path, required=True, help='Frozen full organizer validation run.')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    trial(args.run, args.output)
