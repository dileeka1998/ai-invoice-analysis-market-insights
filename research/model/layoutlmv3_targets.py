"""Build field-specific BIO labels for the shared OCR words and token positions."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from research.data.invoice_labels import HEADER_LABELS, LINE_ITEM_LABELS
from research.data.shared_ocr import Word, read_bbox

FIELD_TYPES = HEADER_LABELS + LINE_ITEM_LABELS
OUTSIDE, BEGIN, INSIDE = 0, 1, 2
TAG_COUNT = 3
IGNORE = -100


@dataclass(frozen=True)
class WordTargets:
    tags: list[list[int]]
    annotations: dict[str, int]
    matched_annotations: dict[str, int]


def word_targets(words: tuple[Word, ...], fields: list[dict], page_index: int) -> WordTargets:
    """Align each field independently so overlapping concepts can share words."""
    boxes = defaultdict(list)
    for field in fields:
        if field['page'] == page_index and field['fieldtype'] in FIELD_TYPES:
            boxes[field['fieldtype']].append(read_bbox(tuple(field['bbox'])))

    owners = [None] * len(FIELD_TYPES)
    seen = [set() for _ in FIELD_TYPES]
    tags = []
    for word in words:
        row = []
        left, top, right, bottom = word.bbox
        word_area = (right - left) * (bottom - top)
        for column, kind in enumerate(FIELD_TYPES):
            candidates = []
            for index, (x0, y0, x1, y1) in enumerate(boxes[kind]):
                width = max(0.0, min(right, x1) - max(left, x0))
                height = max(0.0, min(bottom, y1) - max(top, y0))
                overlap = width * height
                if overlap >= 0.5 * word_area:
                    candidates.append((overlap, -(x1 - x0) * (y1 - y0), -index))
            owner = -max(candidates)[2] if candidates else None
            if owner is None:
                row.append(OUTSIDE)
            else:
                row.append(INSIDE if owner == owners[column] else BEGIN)
                seen[column].add(owner)
            owners[column] = owner
        tags.append(row)

    return WordTargets(
        tags,
        {kind: len(boxes[kind]) for kind in FIELD_TYPES},
        {kind: len(matched) for kind, matched in zip(FIELD_TYPES, seen)},
    )


def first_subword_positions(word_ids: list[int | None], word_count: int) -> list[int]:
    positions = []
    previous = None
    for token_index, word_index in enumerate(word_ids):
        if word_index is None or word_index == previous:
            continue
        if word_index != len(positions):
            raise ValueError('Tokenizer emitted reordered or incomplete OCR words.')
        positions.append(token_index)
        previous = word_index
    if len(positions) != word_count:
        raise ValueError('Tokenizer emitted reordered or incomplete OCR words.')
    return positions


def token_targets(tags: list[list[int]], word_ids: list[int | None]) -> list[list[int]]:
    targets = [[IGNORE] * len(FIELD_TYPES) for _ in word_ids]
    for position, row in zip(first_subword_positions(word_ids, len(tags)), tags):
        targets[position] = list(row)
    return targets
