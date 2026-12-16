"""Evaluate a conservative description merge within existing predicted DocILE rows."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
import json
from pathlib import Path
from zipfile import ZipFile

from docile.dataset import BBox, CachingConfig, Dataset, Field
from docile.evaluation.evaluate import compute_metrics
from docile.evaluation.line_item_matching import get_lir_matches
from docile.evaluation.pcc import get_document_pccs

from research.data.prepare_docile_pilot import write_json
from research.model.train_invoice_model import ARCHIVE, sha256_file
from tools.docile_organizer_finetune import DESCRIPTION
from tools.docile_row_grouping_trial import same_line
from tools.docile_validation_row_study import validation_ids


MIN_COMMON_VERTICAL_OVERLAP = .75
MAX_HORIZONTAL_GAP_IN_HEIGHTS = 4.0
MIN_COLUMN_OVERLAP = .6
MAX_NEIGHBOR_DISTANCE_IN_HEIGHTS = 10
QUANTITY = 'line_item_quantity'
UNITS = 'line_item_units_of_measure'
UNIT_WORDS = frozenset({'ea', 'each', 'pc', 'pcs', 'unit', 'units'})


def merge_description(fields, pcc):
    descriptions = [field for field in fields if field['fieldtype'] == DESCRIPTION]
    if len(descriptions) < 2 or any(not field.get('text') or field.get('use_only_for_ap') for field in descriptions):
        return None
    ordered = sorted(descriptions, key=lambda field: field['bbox'][0])
    boxes = [BBox(*field['bbox']) for field in ordered]
    common_height = min(box.bottom for box in boxes) - max(box.top for box in boxes)
    if (any(box.height <= 0 or box.width <= 0 for box in boxes)
            or common_height < MIN_COMMON_VERTICAL_OVERLAP * min(box.height for box in boxes)):
        return None
    for left, right in zip(boxes, boxes[1:]):
        gap = right.left - left.right
        if not 0 <= gap <= MAX_HORIZONTAL_GAP_IN_HEIGHTS * max(left.height, right.height):
            return None
    merged_box = boxes[0].union(*boxes[1:])
    if not any(field['fieldtype'] != DESCRIPTION and not field.get('use_only_for_ap')
               and same_line(BBox(*field['bbox']), merged_box) for field in fields):
        return None
    page = ordered[0]['page']
    covered = [pcc.get_covered_pccs(box, page) for box in boxes]
    # An empty geometric gap is fine. Crossing extra OCR characters is a separate hypothesis.
    if not all(covered) or pcc.get_covered_pccs(merged_box, page) != set().union(*covered):
        return None
    scores = [field['score'] for field in ordered if field.get('score') is not None]
    groups = list(dict.fromkeys(group for field in ordered for group in (field.get('groups') or [])))
    return {**ordered[0], 'bbox': merged_box.to_tuple(),
            'text': ' '.join(field['text'] for field in ordered),
            'score': sum(scores) / len(scores) if scores else None,
            'groups': groups}


def column_aligned(first, second):
    left, right = BBox(*first['bbox']), BBox(*second['bbox'])
    overlap = min(left.right, right.right) - max(left.left, right.left)
    distance = abs(left.centroid[1] - right.centroid[1])
    return (
        min(left.width, right.width, left.height, right.height) > 0
        and overlap >= MIN_COLUMN_OVERLAP * max(left.width, right.width)
        and distance <= MAX_NEIGHBOR_DISTANCE_IN_HEIGHTS * max(left.height, right.height)
    )


def unit_word(field):
    return (field.get('text') or '').strip().casefold().rstrip('.')


def competing_column(parts, own_row, neighbors):
    quantities = [f for f in own_row if f['fieldtype'] == QUANTITY and not f.get('use_only_for_ap')]
    for row in neighbors:
        available = [f for f in row if not f.get('use_only_for_ap')]
        for fragment in parts:
            for neighbor in available:
                if not column_aligned(fragment, neighbor):
                    continue
                if neighbor['fieldtype'] in (QUANTITY, UNITS):
                    return 'neighbor_quantity_or_unit_column'
                word = unit_word(fragment)
                if (neighbor['fieldtype'] == DESCRIPTION and word in UNIT_WORDS and word == unit_word(neighbor)
                        and any(column_aligned(quantity, other) for quantity in quantities
                                for other in available if other['fieldtype'] == QUANTITY)):
                    return 'repeated_unit_with_aligned_quantity'
    return None


def repair_descriptions(predictions, pcc, *, blocked=None):
    rows = defaultdict(list)
    for field in predictions:
        row_id = field['line_item_id']
        if isinstance(row_id, int) and row_id > 0:
            rows[field['page'], row_id].append(field)
    replacements = {}
    removed = set()
    decisions = []
    for (page, row_id), fields in rows.items():
        merged = merge_description(fields, pcc)
        if merged is None:
            continue
        parts = [field for field in fields if field['fieldtype'] == DESCRIPTION]
        if blocked is not None:
            neighbors = [rows.get((page, neighbor), []) for neighbor in (row_id - 1, row_id + 1) if neighbor > 0]
            reason = competing_column(parts, fields, neighbors)
            if reason:
                blocked.append({'page': page + 1, 'row': row_id, 'fragments': len(parts), 'reason': reason})
                continue
        replacements[id(parts[0])] = merged
        removed.update(map(id, parts[1:]))
        decisions.append({'page': page + 1, 'row': row_id, 'fragments': len(parts)})
    return [replacements.get(id(field), field) for field in predictions if id(field) not in removed], decisions


def score_predictions(predictions, gold, pcc):
    fields = [Field.from_dict({key: value for key, value in field.items() if key != 'groups'})
              for field in predictions]
    return get_lir_matches(fields, gold, pcc)[0]


def exact_descriptions(matching):
    filtered = matching.filter(fieldtype=DESCRIPTION, exclude_only_for_ap=True)
    return {id(pair.gold) for pair in filtered.matches}


def trial(run, output, *, column_check=False):
    if output.exists():
        raise ValueError('Choose a new report directory.')
    path = run / 'val_predictions_LIR.json'
    original = json.loads(path.read_bytes())
    reference = json.loads((run / 'comparison.json').read_bytes())
    with ZipFile(ARCHIVE) as archive:
        ids = validation_ids(archive)
    if original.keys() != set(ids) or reference['documents'] != len(ids):
        raise ValueError('Use the saved full organizer validation run.')
    dataset = Dataset('within-row-merge-trial', ARCHIVE, docids=ids, load_annotations=False,
                      load_ocr=False, cache_images=CachingConfig.OFF)
    baseline, repaired = {}, {}
    predictions, changes, blocked_by_invoice = {}, {}, {}
    outcomes = Counter(descriptions_recovered=0, previously_correct_descriptions_lost=0)
    for index, document in enumerate(dataset, 1):
        docid = document.docid
        with document:
            pcc = get_document_pccs(document)
            gold = document.annotation.li_fields
            blocked = [] if column_check else None
            predictions[docid], decisions = repair_descriptions(original[docid], pcc, blocked=blocked)
            if blocked:
                blocked_by_invoice[docid] = blocked
            baseline[docid] = score_predictions(original[docid], gold, pcc)
            repaired[docid] = baseline[docid]
            if decisions:
                repaired[docid] = score_predictions(predictions[docid], gold, pcc)
                before = exact_descriptions(baseline[docid])
                after = exact_descriptions(repaired[docid])
                gained, lost = len(after - before), len(before - after)
                outcomes.update(descriptions_recovered=gained, previously_correct_descriptions_lost=lost)
                changes[docid] = {'merge_decisions': decisions, 'descriptions_recovered': gained,
                                  'previously_correct_descriptions_lost': lost}
        if index % 100 == 0:
            print(f'Scored {index}/{len(ids)} validation invoices.', flush=True)
    frozen = compute_metrics(baseline)
    if frozen != reference['inferred']:
        raise ValueError('Recomputed baseline metrics differ from the saved organizer report.')
    report = {
        'scope': 'inspected DocILE validation, frozen predictions and within-row description merge',
        'documents': len(ids),
        'checkpoint_sha256': reference['checkpoint_sha256'],
        'original_predictions_sha256': sha256_file(path),
        'rules': {'min_common_vertical_overlap': MIN_COMMON_VERTICAL_OVERLAP,
                  'max_horizontal_gap_in_heights': MAX_HORIZONTAL_GAP_IN_HEIGHTS,
                  'requires_same_page_numbered_row_and_aligned_non_description_field': True,
                  'rejects_join_that_encloses_extra_ocr_character_centers': True},
        'baseline': frozen, 'repaired': compute_metrics(repaired),
        'descriptions': {
            side: compute_metrics({key: value.filter(fieldtype=DESCRIPTION) for key, value in matches.items()})
            for side, matches in (('baseline', baseline), ('repaired', repaired))
        },
        'documents_changed': len(changes),
        'descriptions_joined': sum(len(change['merge_decisions']) for change in changes.values()),
        **outcomes,
    }
    if column_check:
        report['rules']['neighbor_column_check'] = {
            'min_horizontal_overlap': MIN_COLUMN_OVERLAP,
            'max_neighbor_distance_in_heights': MAX_NEIGHBOR_DISTANCE_IN_HEIGHTS,
            'recognized_repeat_unit_words': sorted(UNIT_WORDS),
        }
        report['blocked_join_reasons'] = dict(Counter(item['reason'] for entries in blocked_by_invoice.values()
                                                      for item in entries))
    output.mkdir(parents=True)
    write_json(output / 'repaired-predictions.json', predictions)
    write_json(output / 'description-joins.json', changes)
    if column_check:
        write_json(output / 'blocked-joins.json', blocked_by_invoice)
    write_json(output / 'comparison.json', report)
    print(json.dumps(report, indent=2))
    print(f'Within-row merge report: {output / "comparison.json"}')


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--run', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--column-check', action='store_true',
                        help='Reject description merges with nearby evidence of a quantity or unit column.')
    args = parser.parse_args()
    trial(args.run, args.output, column_check=args.column_check)
