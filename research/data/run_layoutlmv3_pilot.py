"""Run a single CPU LayoutLMv3 training step on one fitting-only DocILE page."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
from importlib.metadata import version
import json
import math
import os
from pathlib import Path
import platform
from tempfile import TemporaryDirectory
from time import perf_counter
from uuid import uuid4

from research.data.prepare_docile_pilot import ROOT, write_json
from research.data.shared_ocr import (
    OCR_ENGINE, OCR_REVISION, PREPARATION, fitting_pilot_ids, load_ocr, read_bbox,
)

MODEL_ID = 'microsoft/layoutlmv3-base'
REVISION = 'cfbbbff0762e6aab37086fdd4739ad14fe7d5db4'
MODEL_DIR = ROOT / '.local-models' / REVISION
SEED = 20261130
MAX_TOKENS = 512
TARGET = 'document_id'
LEARNING_RATE = 1e-4


def label_words(words, annotations) -> list[int]:
    """Label words whose centers fall inside a document ID box."""
    boxes = [
        read_bbox(field['bbox']) for field in annotations
        if field['page'] == 0 and field['fieldtype'] == TARGET
    ]
    labels = []
    for word in words:
        left, top, right, bottom = word.bbox
        x, y = (left + right) / 2, (top + bottom) / 2
        labels.append(int(any(l <= x <= r and t <= y <= b for l, t, r, b in boxes)))
    return labels


def select_page(pilot: Path, documents, tokenizer):
    for doc, ocr in documents:
        if len(ocr.pages) != 1 or not ocr.pages[0]:
            continue
        words = ocr.pages[0]
        annotation = json.loads((pilot / 'annotations' / f'{doc}.json').read_bytes())
        if annotation['metadata']['page_count'] != 1:
            raise ValueError('Annotation and OCR page counts disagree.')
        labels = label_words(words, annotation['field_extractions'])
        if set(labels) != {0, 1}:
            continue
        ocr_text = ''.join(word.text for word, label in zip(words, labels) if label)
        target_texts = [
            ''.join(field['text'].split()) for field in annotation['field_extractions']
            if field['page'] == 0 and field['fieldtype'] == TARGET and field.get('text')
        ]
        if ''.join(ocr_text.split()) not in target_texts:
            continue
        encoding = tokenizer(
            [word.text for word in words], boxes=[word.layoutlm_box for word in words],
            word_labels=labels, return_tensors='pt', verbose=False,
        )
        if encoding.input_ids.shape[1] > MAX_TOKENS:
            continue
        word_ids = encoding.word_ids()
        supervised = [
            (word_id, label) for word_id, label in zip(word_ids, encoding.labels[0].tolist())
            if label != -100
        ]
        if supervised != list(enumerate(labels)):
            raise ValueError('Tokenizer did not align a single label to each OCR word.')
        if any(box != words[word_id].layoutlm_box
               for word_id, box in zip(word_ids, encoding.bbox[0].tolist())
               if word_id is not None):
            raise ValueError('Tokenizer changed the aligned OCR positions.')
        return doc, ocr, labels, encoding

    raise ValueError('No labelled one-page fitting invoice fits the full token budget.')


def predict_fields(words, word_ids, probabilities):
    """Map first-subword predictions back to OCR spans in contract coordinates."""
    positive = {}
    seen = set()
    for token_index, word_id in enumerate(word_ids):
        if word_id is None or word_id in seen:
            continue
        seen.add(word_id)
        score = probabilities[token_index][1]
        if score > probabilities[token_index][0]:
            positive[word_id] = score

    fields = []
    span = []
    # A sentinel flushes the final run of adjacent positive words.
    for index in range(len(words) + 1):
        if index in positive:
            span.append(index)
        elif span:
            boxes = [words[i].bbox for i in span]
            fields.append({
                'field_id': f'pilot-{len(fields)}',
                'fieldtype': TARGET,
                'text': ' '.join(words[i].text for i in span),
                'source': {'page_index': 0, 'bbox': [
                    min(box[0] for box in boxes), min(box[1] for box in boxes),
                    max(box[2] for box in boxes), max(box[3] for box in boxes),
                ]},
                'confidence': {'value': min(positive[i] for i in span), 'score_type': 'probability'},
                'use_only_for_ap': False,
                'chunk_ids': ['page-0-chunk-0'],
            })
            span = []
    return fields


def extraction_record(run_id, doc, pdf, ocr, fields):
    warnings = [{
        'code': 'FEASIBILITY_ONLY', 'page_index': 0,
        'message': 'Single document-ID head after one step on the same fitting page.',
    }]
    if not fields:
        warnings.append({
            'code': 'NO_FIELDS_FOUND', 'page_index': 0,
            'message': 'The pilot head did not predict a document ID.',
        })
    return {
        'schema_version': '0.1.0', 'kind': 'extraction_result',
        'run_id': run_id, 'created_at': datetime.now(timezone.utc).isoformat(),
        'data_origin': 'docile', 'label_namespace': 'docile',
        'document': {
            'document_id': doc, 'source_sha256': hashlib.sha256(pdf).hexdigest(),
            'media_type': 'application/pdf', 'page_count': 1,
            'pages': [{'page_index': 0, 'status': 'completed'}],
        },
        'method': {
            'name': 'layoutlmv3', 'version': version('transformers'),
            'configuration_id': 'data02-cpu-document-id-v1',
            'model_revision': f'{MODEL_ID}@{REVISION}', 'rules_revision': None,
            'ocr': {'engine': OCR_ENGINE, 'revision': OCR_REVISION, 'input_sha256': ocr.input_sha256},
        },
        'processing': {'status': 'completed', 'errors': [], 'warnings': warnings},
        'predictions': {'header_fields': fields, 'line_items': []},
    }


def peak_working_set_bytes() -> int:
    if os.name == 'nt':
        import psutil
        return psutil.Process().memory_info().peak_wset
    import resource
    peak_rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak_rss if platform.system() == 'Darwin' else peak_rss * 1024


def run_step(pilot, documents, report, threads):
    import pymupdf
    import torch
    from PIL import Image
    from transformers import (
        LayoutLMv3ForTokenClassification, LayoutLMv3ImageProcessor, LayoutLMv3TokenizerFast,
    )

    from contracts.validate import validate_extraction

    torch.set_num_threads(threads)
    torch.manual_seed(SEED)
    tokenizer = LayoutLMv3TokenizerFast.from_pretrained(MODEL_DIR, local_files_only=True)
    processor = LayoutLMv3ImageProcessor.from_pretrained(
        MODEL_DIR, local_files_only=True, apply_ocr=False,
    )
    doc, ocr, labels, inputs = select_page(pilot, documents, tokenizer)
    pdf = (pilot / 'pdfs' / f'{doc}.pdf').read_bytes()
    with pymupdf.open(stream=pdf, filetype='pdf') as source:
        if len(source) != len(ocr.pages):
            raise ValueError('PDF and OCR page counts disagree.')
        pixmap = source[0].get_pixmap(dpi=144, colorspace=pymupdf.csRGB, alpha=False)
        image = Image.frombytes('RGB', (pixmap.width, pixmap.height), pixmap.samples)

    word_ids = inputs.word_ids()
    model_inputs = dict(inputs)
    model_inputs.update(processor(image, return_tensors='pt'))
    model = LayoutLMv3ForTokenClassification.from_pretrained(
        MODEL_DIR, local_files_only=True, use_safetensors=True,
        id2label={0: 'O', 1: TARGET}, label2id={'O': 0, TARGET: 1}, num_labels=2,
    )
    model.train()
    optimizer = torch.optim.SGD(model.parameters(), lr=LEARNING_RATE)
    start = perf_counter()
    output = model(**model_inputs)
    forward_seconds = perf_counter() - start
    loss = output.loss.item()
    if not math.isfinite(loss):
        raise ValueError('Training loss is not finite.')
    start = perf_counter()
    output.loss.backward()
    backward_seconds = perf_counter() - start
    gradient = next(model.classifier.parameters()).grad
    if gradient is None or not torch.isfinite(gradient).all() or not torch.any(gradient):
        raise ValueError('Expected a finite, nonzero classifier gradient.')
    start = perf_counter()
    optimizer.step()
    optimizer_seconds = perf_counter() - start
    training_peak = peak_working_set_bytes()
    model.eval()
    del model_inputs['labels']
    with torch.inference_mode():
        probabilities = model(**model_inputs).logits[0].softmax(dim=-1).tolist()
    fields = predict_fields(ocr.pages[0], word_ids, probabilities)
    run_id = f'data02-{uuid4().hex}'
    extraction = validate_extraction(extraction_record(run_id, doc, pdf, ocr, fields))

    report.update({
        'run_id': run_id, 'checkpoint': f'{MODEL_ID}@{REVISION}', 'device': 'CPU',
        'platform': platform.platform(), 'python': platform.python_version(),
        'packages': {name: version(name) for name in ['torch', 'transformers', 'PyMuPDF', 'Pillow']},
        'threads': threads, 'batch_size': 1, 'seed': SEED, 'learning_rate': LEARNING_RATE,
        'target_label': TARGET, 'selected_page_words': len(labels), 'positive_words': sum(labels),
        'text_tokens': len(word_ids), 'image_shape': list(model_inputs['pixel_values'].shape),
        'loss': loss, 'forward_seconds': forward_seconds, 'backward_seconds': backward_seconds,
        'optimizer_seconds': optimizer_seconds, 'peak_working_set_bytes_through_update': training_peak,
        'predicted_spans': len(fields), 'contract_validated': True,
    })
    runs = ROOT / '.local-runs' / 'data02'
    runs.mkdir(parents=True, exist_ok=True)
    destination = runs / run_id
    with TemporaryDirectory(dir=runs) as temporary:
        staged = Path(temporary) / 'run'
        write_json(staged / 'extraction.json', extraction)
        write_json(staged / 'metrics.json', report)
        staged.rename(destination)
    return destination


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ocr-only', action='store_true', help='Check all pilot OCR without model dependencies.')
    parser.add_argument('--threads', type=int, default=4, help='Number of PyTorch CPU threads.')
    args = parser.parse_args()
    if args.threads < 1:
        parser.error('--threads must be positive.')
    pilot = PREPARATION / 'pilot'
    try:
        documents = [
            (doc, load_ocr(pilot / 'ocr' / f'{doc}.json'))
            for doc in fitting_pilot_ids(PREPARATION)
        ]
        report = {
            'pilot_documents': len(documents),
            'ocr_pages': sum(len(ocr.pages) for _, ocr in documents),
            'ocr_words': sum(len(page) for _, ocr in documents for page in ocr.pages),
        }
        if not args.ocr_only:
            destination = run_step(pilot, documents, report, args.threads)
            print(f'Private run artifacts: {destination.relative_to(ROOT)}')
    except (ValueError, OSError, KeyError, ImportError, RuntimeError) as error:
        parser.exit(1, f'Pilot failed ({type(error).__name__}): {error}\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
