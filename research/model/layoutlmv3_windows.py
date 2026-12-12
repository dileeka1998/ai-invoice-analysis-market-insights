"""Run bounded, overlapping LayoutLMv3 windows on each page of a PDF."""
from __future__ import annotations

from bisect import bisect_left
from dataclasses import dataclass

from research.model.layoutlmv3_inputs import MAX_TOKENS, render_pdf_page, tokenize_text_page
from research.model.layoutlmv3_output import assemble_predictions, decode_words
from research.model.layoutlmv3_reconcile import deduplicate_spans, reconcile_rows, recover_boundary_words, same_ocr_line
from research.model.layoutlmv3_targets import first_subword_positions

SPECIAL_TOKENS = 2
DEFAULT_OVERLAP = 64


@dataclass(frozen=True)
class TokenWindow:
    start: int
    stop: int

    @property
    def model_tokens(self) -> int:
        return self.stop - self.start + SPECIAL_TOKENS


def plan_windows(token_count: int, overlap: int = DEFAULT_OVERLAP,
                 max_tokens: int = MAX_TOKENS) -> list[TokenWindow]:
    content_limit = max_tokens - SPECIAL_TOKENS
    if token_count < 0 or not 3 <= max_tokens <= MAX_TOKENS or not 1 <= overlap < content_limit:
        raise ValueError('Use a positive overlap smaller than the window content limit.')
    windows = []
    start = 0
    while start < token_count:
        stop = min(start + content_limit, token_count)
        windows.append(TokenWindow(start, stop))
        if stop == token_count:
            break
        start = stop - overlap
    return windows


def word_owners(positions: list[int], windows: list[TokenWindow]) -> list[int]:
    """Choose the window with most context on both sides of each first subword."""
    owners = [-1] * len(positions)
    context = [-1] * len(positions)
    for index, window in enumerate(windows):
        first = bisect_left(positions, window.start)
        last = bisect_left(positions, window.stop)
        for word_index in range(first, last):
            position = positions[word_index]
            margin = min(position - window.start, window.stop - 1 - position)
            if margin > context[word_index]:
                owners[word_index], context[word_index] = index, margin
    if -1 in owners:
        raise ValueError('Window schedule left OCR words uncovered.')
    return owners


def predict_page(model, encoding, words, pixel_values, page_index: int, overlap: int, reconcile: bool = True):
    import torch

    word_ids = encoding.word_ids()
    if word_ids[0] is not None or word_ids[-1] is not None or None in word_ids[1:-1]:
        raise ValueError('Expected one tokenizer special token at each end of the page.')
    # Window offsets omit the leading and trailing special tokens.
    positions = [index - 1 for index in first_subword_positions(word_ids, len(words))]
    token_count = len(word_ids) - SPECIAL_TOKENS
    windows = plan_windows(token_count, overlap)
    owners = word_owners(positions, windows)
    owned_words = [[] for _ in windows]
    for word_index, owner in enumerate(owners):
        owned_words[owner].append(word_index)
    boundary_words = [[] for _ in windows]
    if reconcile:
        for word_index in range(1, len(words)):
            previous_owner = owners[word_index - 1]
            if (previous_owner != owners[word_index] and positions[word_index] < windows[previous_owner].stop
                    and same_ocr_line(words[word_index - 1], words[word_index])):
                boundary_words[previous_owner].append(word_index)
    probabilities = [None] * len(words)
    alternatives = {}
    trace = []
    for index, window in enumerate(windows):
        inputs = {
            name: torch.cat((tensor[:, :1], tensor[:, window.start + 1:window.stop + 1], tensor[:, -1:]), dim=1)
            for name, tensor in encoding.items()
        }
        logits = model(**inputs, pixel_values=pixel_values)[0]
        selected = owned_words[index]
        offsets = [positions[word_index] - window.start + 1 for word_index in selected]
        for word_index, scores in zip(selected, logits[offsets].softmax(dim=-1).tolist()):
            probabilities[word_index] = scores
        chunk_id = f'page-{page_index}-chunk-{index}'
        for word_index in boundary_words[index]:
            offsets = [positions[word_index - 1] - window.start + 1, positions[word_index] - window.start + 1]
            preceding, current = logits[offsets].softmax(dim=-1).tolist()
            alternatives[word_index] = chunk_id, preceding, current
        trace.append({
            'chunk_id': chunk_id,
            'start_token': window.start, 'stop_token': window.stop,
            'model_tokens': window.model_tokens, 'owned_words': len(selected),
        })

    chunks = [trace[owner]['chunk_id'] for owner in owners]
    repairs = recover_boundary_words(probabilities, alternatives)
    alternate_chunks = {(repair['word_index'], repair['fieldtype']): repair['chunk_id'] for repair in repairs}
    spans = decode_words(words, probabilities, page_index, chunks, alternate_chunks)
    unique_spans = deduplicate_spans(spans) if reconcile else spans
    return unique_spans, {
        'page_index': page_index, 'ocr_words': len(words), 'content_tokens': token_count,
        'windows': trace, 'word_owners': owners,
        'boundary_repairs': repairs, 'duplicate_spans_removed': len(spans) - len(unique_spans),
    }


def predict_pdf(model, tokenizer, processor, pdf: bytes, ocr, overlap: int = DEFAULT_OVERLAP,
                *, reconcile: bool = True):
    import pymupdf
    import torch

    # Validate the settings even when all pages lack OCR text.
    plan_windows(0, overlap)
    spans, trace = [], []
    with pymupdf.open(stream=pdf, filetype='pdf') as source, torch.inference_mode():
        if len(source) != len(ocr.pages):
            raise ValueError('PDF and OCR page counts disagree.')
        for page_index, words in enumerate(ocr.pages):
            if not words:
                trace.append({
                    'page_index': page_index, 'ocr_words': 0, 'content_tokens': 0,
                    'windows': [], 'word_owners': [],
                    'boundary_repairs': [], 'duplicate_spans_removed': 0,
                })
                continue
            encoding = tokenize_text_page(tokenizer, words)
            image = render_pdf_page(source[page_index])
            pixels = processor(image, return_tensors='pt')['pixel_values']
            page_spans, page_trace = predict_page(model, encoding, words, pixels, page_index, overlap, reconcile)
            spans.extend(page_spans)
            trace.append(page_trace)
    predictions = assemble_predictions(spans)
    if reconcile:
        predictions['line_items'] = reconcile_rows(predictions['line_items'])
    return predictions, trace
