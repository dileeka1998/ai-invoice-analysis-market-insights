"""Exercise the full LayoutLMv3 invoice head on one fitting-only page."""
from __future__ import annotations

import argparse
from importlib.metadata import version
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from uuid import uuid4

from contracts.validate import validate_extraction
from research.data.invoice_labels import HEADER_LABELS, LINE_ITEM_LABELS
from research.data.prepare_docile_pilot import ROOT, write_json
from research.data.shared_ocr import PREPARATION, fitting_pilot_ids, load_ocr
from research.model.layoutlmv3_inputs import MAX_TOKENS, MODEL_DIR, MODEL_ID, REVISION, pdf_page_image
from research.model.layoutlmv3_output import assemble_predictions, decode_page, model_record
from research.model.layoutlmv3_targets import FIELD_TYPES, OUTSIDE, first_subword_positions, token_targets, word_targets

CONFIGURATION = 'model01-invoice-bio-v1'
SEED = 20261130
LEARNING_RATE = 1e-4


def select_page(preparation: Path, tokenizer):
    pilot = preparation / 'pilot'
    for doc in fitting_pilot_ids(preparation):
        ocr = load_ocr(pilot / 'ocr' / f'{doc}.json')
        if len(ocr.pages) != 1 or not ocr.pages[0]:
            continue
        words = ocr.pages[0]
        encoding = tokenizer(
            [word.text for word in words], boxes=[word.layoutlm_box for word in words],
            truncation=False, return_tensors='pt', verbose=False,
        )
        if encoding.input_ids.size(1) > MAX_TOKENS:
            continue
        annotation = json.loads((pilot / 'annotations' / f'{doc}.json').read_bytes())
        if annotation['metadata']['page_count'] != 1:
            raise ValueError('Annotation and OCR page counts disagree.')
        fields = annotation['field_extractions'] + annotation['line_item_extractions']
        targets = word_targets(words, fields, page_index=0)
        matched = targets.matched_annotations
        if not (any(matched[kind] for kind in HEADER_LABELS) and any(matched[kind] for kind in LINE_ITEM_LABELS)):
            continue

        word_ids = encoding.word_ids()
        first_subword_positions(word_ids, len(words))
        for word_index, box in zip(word_ids, encoding.bbox[0].tolist()):
            if word_index is not None and box != words[word_index].layoutlm_box:
                raise ValueError('Tokenizer changed the aligned OCR positions.')
        return doc, ocr, encoding, targets

    raise ValueError('No complete fitting page with aligned header and line-item targets fits the token budget.')


def run(preparation: Path, threads: int) -> tuple[Path, dict]:
    import torch
    from transformers import LayoutLMv3ImageProcessor, LayoutLMv3TokenizerFast

    from research.model.layoutlmv3_invoice import InvoiceLayoutLMv3, field_loss

    torch.set_num_threads(threads)
    torch.manual_seed(SEED)
    tokenizer = LayoutLMv3TokenizerFast.from_pretrained(MODEL_DIR, local_files_only=True)
    processor = LayoutLMv3ImageProcessor.from_pretrained(
        MODEL_DIR, local_files_only=True, apply_ocr=False,
    )
    doc, ocr, encoding, labels = select_page(preparation, tokenizer)
    word_ids = encoding.word_ids()
    pdf = (preparation / 'pilot' / 'pdfs' / f'{doc}.pdf').read_bytes()
    image = pdf_page_image(pdf, page_index=0, expected_pages=len(ocr.pages))
    inputs = dict(encoding)
    inputs.update(processor(image, return_tensors='pt'))
    targets = torch.tensor([token_targets(labels.tags, word_ids)], dtype=torch.long)
    model = InvoiceLayoutLMv3.from_local_checkpoint()
    model.train()
    optimizer = torch.optim.SGD(model.parameters(), lr=LEARNING_RATE)
    start = perf_counter()
    logits = model(**inputs)
    loss = field_loss(logits, targets)
    loss_value = loss.item()
    if not math.isfinite(loss_value):
        raise ValueError('Invoice BIO training loss is not finite.')
    loss.backward()
    gradient = model.classifier.weight.grad
    if gradient is None or not torch.isfinite(gradient).all() or not torch.any(gradient):
        raise ValueError('Expected a finite, nonzero invoice classifier gradient.')
    optimizer.step()
    step_seconds = perf_counter() - start

    model.eval()
    with torch.inference_mode():
        probabilities = model(**inputs)[0].softmax(dim=-1).tolist()
    spans = decode_page(ocr.pages[0], word_ids, probabilities, page_index=0)
    predictions = assemble_predictions(spans)
    run_id = f'model01-{uuid4().hex}'
    record = validate_extraction(model_record(
        run_id, doc, pdf, ocr, predictions, CONFIGURATION,
        'Invoice BIO head after one step on the same fitting page.',
        'The invoice BIO head did not emit a field.',
    ))
    summary = {
        'run_id': run_id, 'configuration_id': CONFIGURATION, 'checkpoint': f'{MODEL_ID}@{REVISION}',
        'data_split': 'fitting-pilot', 'device': 'CPU', 'threads': threads, 'seed': SEED,
        'learning_rate': LEARNING_RATE, 'packages': {name: version(name) for name in ('torch', 'transformers')},
        'ocr_words': len(ocr.pages[0]), 'text_tokens': len(word_ids), 'logits_shape': list(logits.shape),
        'image_shape': list(inputs['pixel_values'].shape),
        'annotated_fields_by_type': labels.annotations, 'aligned_fields_by_type': labels.matched_annotations,
        'positive_words_by_type': {
            kind: sum(row[index] != OUTSIDE for row in labels.tags) for index, kind in enumerate(FIELD_TYPES)
        },
        'loss': loss_value, 'training_step_seconds': step_seconds,
        'predicted_header_fields': len(predictions['header_fields']),
        'predicted_line_items': len(predictions['line_items']),
        'predicted_line_item_fields': sum(len(row['fields']) for row in predictions['line_items']),
        'contract_validated': True,
    }

    runs = ROOT / '.local-runs' / 'model01'
    runs.mkdir(parents=True, exist_ok=True)
    destination = runs / run_id
    with TemporaryDirectory(dir=runs) as temporary:
        staged = Path(temporary) / 'run'
        write_json(staged / 'extraction.json', record)
        write_json(staged / 'summary.json', summary)
        staged.rename(destination)
    return destination, summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--threads', type=int, default=4, help='Number of PyTorch CPU threads.')
    args = parser.parse_args()
    if args.threads < 1:
        parser.error('--threads must be positive.')
    try:
        destination, summary = run(PREPARATION, args.threads)
    except (ValueError, OSError, KeyError, ImportError, RuntimeError) as error:
        parser.exit(1, f'Invoice pilot failed ({type(error).__name__}). Check the local fitting pilot and model environment.\n')
    print(f'Private run artifacts: {destination.relative_to(ROOT)}')
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
