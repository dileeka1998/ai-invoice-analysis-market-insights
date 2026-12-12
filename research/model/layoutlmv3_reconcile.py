"""Reconcile window-boundary evidence and conservative cross-page continuations."""
from dataclasses import replace
import re

from research.data.invoice_labels import DESCRIPTION, LINE_ITEM_LABELS
from research.model.layoutlmv3_output import Span
from research.model.layoutlmv3_targets import FIELD_TYPES, INSIDE, OUTSIDE

CONTINUATION_FIELDS = ('vendor_name', DESCRIPTION)


def same_ocr_line(left, right) -> bool:
    gap = right.bbox[0] - left.bbox[2]
    return left.line_index == right.line_index and -0.005 <= gap <= 0.035


def winning_tag(scores):
    return max(range(len(scores)), key=scores.__getitem__)


def recover_boundary_words(probabilities, alternatives):
    """Recover Outside words only when the previous window supports continuation."""
    repairs = []
    for word_index, (alternate_chunk, preceding, current) in sorted(alternatives.items()):
        selected = probabilities[word_index]
        previous = probabilities[word_index - 1]
        for kind in CONTINUATION_FIELDS:
            column = FIELD_TYPES.index(kind)
            if (
                winning_tag(previous[column]) == OUTSIDE
                or winning_tag(selected[column]) != OUTSIDE
                or winning_tag(preceding[column]) == OUTSIDE
                or winning_tag(current[column]) != INSIDE
                or current[column][INSIDE] < 0.65
                or current[column][INSIDE] <= selected[column][OUTSIDE]
            ):
                continue
            selected[column] = current[column]
            repairs.append({'word_index': word_index, 'fieldtype': kind, 'chunk_id': alternate_chunk})
    return repairs


def deduplicate_spans(spans: list[Span]) -> list[Span]:
    unique = {}
    for span in spans:
        key = span.fieldtype, span.page_index, tuple((word.text, word.bbox) for word in span.words)
        previous = unique.get(key)
        if previous is None:
            unique[key] = span
        else:
            unique[key] = replace(
                previous, confidence=max(previous.confidence, span.confidence),
                chunk_ids=tuple(dict.fromkeys(previous.chunk_ids + span.chunk_ids)),
            )
    return list(unique.values())


def continues_on_next_page(left, right) -> bool:
    left_fields, right_fields = left['fields'], right['fields']
    left_desc = [field for field in left_fields if field['fieldtype'] == DESCRIPTION]
    right_desc = [field for field in right_fields if field['fieldtype'] == DESCRIPTION]
    if len(left_desc) != 1 or len(right_desc) != 1:
        return False
    earlier, later = left_desc[0], right_desc[0]
    earlier_page, later_page = earlier['source']['page_index'], later['source']['page_index']
    # Already combined rows cannot be used as an anchor for a third page.
    if (
        later_page != earlier_page + 1
        or any(field['source']['page_index'] != earlier_page for field in left_fields)
        or any(field['source']['page_index'] != later_page for field in right_fields)
    ):
        return False
    left_box, right_box = earlier['source']['bbox'], later['source']['bbox']
    if left_box[3] < 0.85 or right_box[1] > 0.15 or abs(left_box[0] - right_box[0]) > 0.06:
        return False
    numeric_kinds = set(LINE_ITEM_LABELS) - {DESCRIPTION}
    left_kinds = {field['fieldtype'] for field in left_fields} & numeric_kinds
    right_kinds = {field['fieldtype'] for field in right_fields} & numeric_kinds
    if not (left_kinds or right_kinds) or left_kinds & right_kinds:
        return False
    before, after = earlier['text'].rstrip(), later['text'].lstrip()
    return (
        before.casefold() != after.casefold()
        and re.search(r'[^\W\d_]([-\u00ad]|,)$', before) is not None
        and bool(after)
        and after[0].islower()
    )


def reconcile_rows(rows: list[dict]) -> list[dict]:
    result = []
    for row in rows:
        if result and continues_on_next_page(result[-1], row):
            result[-1]['fields'] = result[-1]['fields'] + row['fields']
        else:
            result.append({'line_item_id': len(result), 'fields': row['fields']})
    return result
