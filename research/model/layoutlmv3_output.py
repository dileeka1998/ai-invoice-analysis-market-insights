"""Decode LayoutLMv3 field spans and group line-item fields in page coordinates."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
from importlib.metadata import version

from research.data.invoice_labels import HEADER_LABELS
from research.data.shared_ocr import OCR_ENGINE, OCR_REVISION, SharedOCR, Word, covering_box
from research.model.layoutlmv3_inputs import MODEL_ID, REVISION
from research.model.layoutlmv3_targets import BEGIN, FIELD_TYPES, OUTSIDE, TAG_COUNT, first_subword_positions


@dataclass(frozen=True)
class Span:
    fieldtype: str
    page_index: int
    words: tuple[Word, ...]
    confidence: float
    chunk_ids: tuple[str, ...] = ()

    @property
    def y_centre(self) -> float:
        box = self.words[0].bbox
        return (box[1] + box[3]) / 2

    @property
    def height(self) -> float:
        box = self.words[0].bbox
        return box[3] - box[1]


def decode_page(words, word_ids, probabilities, page_index: int) -> list[Span]:
    if len(word_ids) != len(probabilities):
        raise ValueError('Token predictions and OCR word IDs have different lengths.')
    positions = first_subword_positions(word_ids, len(words))
    return decode_words(words, [probabilities[position] for position in positions], page_index)


def decode_words(words, word_probabilities, page_index: int, word_chunks: list[str] | None = None,
                 alternate_chunks: dict[tuple[int, str], str] | None = None) -> list[Span]:
    if len(words) != len(word_probabilities) or (word_chunks is not None and len(word_chunks) != len(words)):
        raise ValueError('Word predictions and provenance must align with the OCR words.')
    winners = []
    for row in word_probabilities:
        if len(row) != len(FIELD_TYPES) or any(len(scores) != TAG_COUNT for scores in row):
            raise ValueError('Model output has an unexpected field or BIO tag count.')
        winners.append([max(enumerate(scores), key=lambda pair: pair[1]) for scores in row])

    spans = []
    alternate_chunks = alternate_chunks or {}
    for column, kind in enumerate(FIELD_TYPES):
        start = None
        scores = []
        # A final outside tag flushes any span that reaches the last word.
        tags = [row[column] for row in winners] + [(OUTSIDE, 0.0)]
        for index, (tag, score) in enumerate(tags):
            if tag in (BEGIN, OUTSIDE) and start is not None:
                chunks = ()
                if word_chunks is not None:
                    chunks = tuple(dict.fromkeys(
                        alternate_chunks.get((word_index, kind), word_chunks[word_index])
                        for word_index in range(start, index)
                    ))
                spans.append(Span(kind, page_index, tuple(words[start:index]), min(scores), chunks))
                start, scores = None, []
            if tag != OUTSIDE:
                if start is None:
                    start = index
                scores.append(score)
    return spans


def assemble_predictions(spans: list[Span]) -> dict:
    ordered = sorted(spans, key=lambda span: (span.page_index, span.y_centre, span.words[0].bbox[0]))
    headers, rows, anchors = [], [], []
    for index, span in enumerate(ordered):
        field = {
            'field_id': f'model-field-{index}', 'fieldtype': span.fieldtype,
            'text': ' '.join(word.text for word in span.words),
            'source': {
                'page_index': span.page_index,
                'bbox': list(covering_box([word.bbox for word in span.words])),
            },
            'confidence': {'value': span.confidence, 'score_type': 'probability'},
            'use_only_for_ap': False, 'chunk_ids': list(span.chunk_ids or (f'page-{span.page_index}-chunk-0',)),
        }
        if span.fieldtype in HEADER_LABELS:
            headers.append(field)
            continue
        if anchors:
            anchor = anchors[-1]
            tolerance = max(0.003, min(0.012, min(span.height, anchor.height) * 0.55))
            if anchor.page_index == span.page_index and abs(span.y_centre - anchor.y_centre) <= tolerance:
                rows[-1]['fields'].append(field)
                continue
        anchors.append(span)
        rows.append({'line_item_id': len(rows), 'fields': [field]})
    return {'header_fields': headers, 'line_items': rows}


def model_record(run_id: str, document_id: str, pdf: bytes, ocr: SharedOCR, predictions: dict,
                 configuration_id: str, warning: str, empty_message: str, model_revision: str | None = None) -> dict:
    """Build the shared contract envelope for an entirely processed fitting PDF."""
    warnings = [{'code': 'FEASIBILITY_ONLY', 'page_index': 0, 'message': warning}]
    if not (predictions['header_fields'] or predictions['line_items']):
        warnings.append({'code': 'NO_FIELDS_FOUND', 'page_index': 0, 'message': empty_message})
    return {
        'schema_version': '0.1.0', 'kind': 'extraction_result',
        'run_id': run_id, 'created_at': datetime.now(timezone.utc).isoformat(),
        'data_origin': 'docile', 'label_namespace': 'docile',
        'document': {
            'document_id': document_id, 'source_sha256': hashlib.sha256(pdf).hexdigest(),
            'media_type': 'application/pdf', 'page_count': len(ocr.pages),
            'pages': [{'page_index': index, 'status': 'completed'} for index in range(len(ocr.pages))],
        },
        'method': {
            'name': 'layoutlmv3', 'version': version('transformers'),
            'configuration_id': configuration_id,
            'model_revision': model_revision or f'{MODEL_ID}@{REVISION}', 'rules_revision': None,
            'ocr': {'engine': OCR_ENGINE, 'revision': OCR_REVISION, 'input_sha256': ocr.input_sha256},
        },
        'processing': {'status': 'completed', 'errors': [], 'warnings': warnings},
        'predictions': predictions,
    }
