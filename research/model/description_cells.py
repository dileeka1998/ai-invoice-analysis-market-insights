"""Development candidate for joining two descriptions inside a table cell."""
from collections import Counter
from dataclasses import dataclass

from research.data.invoice_labels import AMOUNT, DESCRIPTION, PRICE
from research.data.shared_ocr import Box, SharedOCR, Word, covering_box


@dataclass(frozen=True)
class Fragment:
    row_id: int
    field: dict
    word_ids: tuple[int, ...]
    box: Box

    @property
    def page(self):
        return self.field['source']['page_index']


def centre(box):
    return (box[1] + box[3]) / 2


def height(box):
    return box[3] - box[1]


def covered_words(words: tuple[Word, ...], box: Box) -> tuple[int, ...]:
    left, top, right, bottom = box
    return tuple(
        index for index, word in enumerate(words)
        if left <= (word.bbox[0] + word.bbox[2]) / 2 <= right
        and top <= centre(word.bbox) <= bottom
    )


def same_visual_line(left, right):
    return abs(centre(left) - centre(right)) <= 0.45 * min(height(left), height(right))


def fragment(row_id, field, words):
    box = tuple(field['source']['bbox'])
    indices = covered_words(words, box)
    if (
        not indices
        or ' '.join(words[index].text for index in indices) != field['text']
        or covering_box([words[index].bbox for index in indices]) != box
        or not all(same_visual_line(words[indices[0]].bbox, words[index].bbox) for index in indices)
    ):
        return None
    return Fragment(row_id, field, indices, box)


def join_pair(anchor, other, words, column_edge):
    if anchor.field['text'].casefold() == other.field['text'].casefold():
        return None
    if set(anchor.word_ids) & set(other.word_ids):
        return None
    combined = covering_box([anchor.box, other.box])
    scale = min(height(anchor.box), height(other.box))
    if combined[2] >= column_edge:
        return None

    if same_visual_line(anchor.box, other.box):
        left, right = sorted((anchor, other), key=lambda item: item.box[0])
        if not 0 <= right.box[0] - left.box[2] <= 2 * scale:
            return None
        ordered_words = sorted((*anchor.word_ids, *other.word_ids), key=lambda i: words[i].bbox[0])
    else:
        top, bottom = sorted((anchor, other), key=lambda item: item.box[1])
        if (
            anchor.row_id == other.row_id
            or not 0 <= bottom.box[1] - top.box[3] <= scale
            or abs(top.box[0] - bottom.box[0]) > scale
        ):
            return None
        ordered_words = [
            index for item in (top, bottom)
            for index in sorted(item.word_ids, key=lambda i: words[i].bbox[0])
        ]
    if set(covered_words(words, combined)) != set(ordered_words):
        return None
    return {
        **anchor.field,
        'text': ' '.join(words[index].text for index in ordered_words),
        'source': {**anchor.field['source'], 'bbox': list(combined)},
        'confidence': {
            **anchor.field['confidence'],
            'value': min(anchor.field['confidence']['value'], other.field['confidence']['value']),
        },
        'chunk_ids': list(dict.fromkeys(anchor.field['chunk_ids'] + other.field['chunk_ids'])),
    }


def join_description_cells(predictions: dict, ocr: SharedOCR) -> tuple[dict, list[tuple[str, str]]]:
    """Apply unambiguous pairwise joins to raw MODEL-04 predictions with matching OCR."""
    donors, descriptions, anchors = [], [], {}
    rows = predictions['line_items']
    for row in rows:
        row_id = row['line_item_id']
        fields = row['fields']
        for field in fields:
            if field['fieldtype'] != DESCRIPTION:
                continue
            page = field['source']['page_index']
            item = fragment(row_id, field, ocr.pages[page])
            if item is None:
                continue
            descriptions.append(item)
            prices = [
                value['source']['bbox'] for value in fields
                if value['fieldtype'] in (PRICE, AMOUNT) and value['source']['page_index'] == page
                and same_visual_line(item.box, value['source']['bbox'])
                and value['source']['bbox'][0] > item.box[2]
            ]
            if prices:
                anchors[field['field_id']] = min(box[0] for box in prices)
            if len(fields) == 1:
                donors.append(item)

    proposals = {}
    for anchor in descriptions:
        anchor_id = anchor.field['field_id']
        if anchor_id not in anchors:
            continue
        for other in descriptions:
            other_id = other.field['field_id']
            if other.page != anchor.page or other_id == anchor_id:
                continue
            if other_id in anchors and anchor.row_id == other.row_id and other.box[0] < anchor.box[0]:
                continue
            if other.row_id != anchor.row_id and other not in donors:
                continue
            joined = join_pair(anchor, other, ocr.pages[anchor.page], anchors[anchor_id])
            if joined is not None:
                proposals[anchor_id, other_id] = joined

    degrees = Counter(field_id for pair in proposals for field_id in pair)
    replacements, removed, joins = {}, set(), []
    for (anchor_id, donor_id), merged in proposals.items():
        if degrees[anchor_id] == degrees[donor_id] == 1:
            replacements[anchor_id] = merged
            removed.add(donor_id)
            joins.append((anchor_id, donor_id))

    joined_rows = []
    for row in rows:
        fields = [
            replacements.get(field['field_id'], field)
            for field in row['fields'] if field['field_id'] not in removed
        ]
        if fields:
            joined_rows.append({**row, 'fields': fields})
    return {**predictions, 'line_items': joined_rows}, joins
