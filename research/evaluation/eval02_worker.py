"""Single-process inference worker for the frozen extraction comparison."""
from contextlib import redirect_stdout
from datetime import datetime, timezone
import hashlib
from importlib.metadata import version
import json
import sys
from time import perf_counter
from zipfile import ZipFile

from contracts.validate import validate_extraction
from research.baseline.header_rules import extract_headers
from research.baseline.line_item_rules import extract_line_items
from research.data.prepare_docile_pilot import ROOT
from research.data.shared_ocr import OCR_ENGINE, OCR_REVISION, decode_ocr
from research.model.layoutlmv3_inputs import render_pdf_page, tokenize_text_page
from research.model.layoutlmv3_output import assemble_predictions
from research.model.layoutlmv3_reconcile import reconcile_rows
from research.model.layoutlmv3_windows import predict_page
from research.model.train_invoice_model import ARCHIVE, processors


def empty_predictions():
    return {'header_fields': [], 'line_items': []}


def issue(code, message, page_index=None):
    return {'code': code, 'message': message, 'page_index': page_index}


def extraction(docid, run_id, method, settings, predictions, errors, pages=(), pdf_sha=None, ocr_sha=None):
    completed = pages.count('completed')
    status = 'completed' if not errors else 'partial' if completed else 'failed'
    is_model = method == 'layoutlmv3'
    warnings = []
    if status == 'completed' and not any(predictions.values()):
        warnings.append(issue('NO_FIELDS_FOUND', 'No invoice fields were emitted.'))
    return {
        'schema_version': '0.1.0', 'kind': 'extraction_result', 'run_id': run_id,
        'created_at': datetime.now(timezone.utc).isoformat(), 'data_origin': 'docile',
        'label_namespace': 'docile',
        'document': {
            'document_id': docid, 'source_sha256': pdf_sha, 'media_type': 'application/pdf',
            'page_count': len(pages) or None,
            'pages': [{'page_index': index, 'status': state} for index, state in enumerate(pages)],
        },
        'method': {
            'name': 'layoutlmv3' if is_model else 'ocr_rules',
            'version': version('transformers') if is_model else '1',
            'configuration_id': settings['revision'],
            'model_revision': f"sha256:{settings['checkpoint_sha256']}" if is_model else None,
            'rules_revision': None if is_model else settings['revision'],
            'ocr': {'engine': OCR_ENGINE, 'revision': OCR_REVISION, 'input_sha256': ocr_sha},
        },
        'processing': {'status': status, 'errors': errors, 'warnings': warnings},
        'predictions': predictions,
    }


def predict_model(pdf, ocr, model, tokenizer, processor, overlap):
    import pymupdf
    import torch

    spans, errors = [], []
    pages = ['completed'] * len(ocr.pages)
    with pymupdf.open(stream=pdf, filetype='pdf') as source, torch.inference_mode():
        if len(source) != len(pages):
            raise ValueError('PDF and OCR page counts disagree.')
        for page_index, words in enumerate(ocr.pages):
            if not words:
                continue
            try:
                encoding = tokenize_text_page(tokenizer, words)
                image = render_pdf_page(source[page_index])
                pixels = processor(image, return_tensors='pt')['pixel_values']
                page_spans, _ = predict_page(model, encoding, words, pixels, page_index, overlap)
            except (OSError, RuntimeError, ValueError) as error:
                print(f'Model page {page_index} failed ({type(error).__name__}).', file=sys.stderr)
                pages[page_index] = 'failed'
                errors.append(issue('PAGE_EXTRACTION_FAILED', 'Page extraction failed.', page_index))
            else:
                spans.extend(page_spans)
    predictions = assemble_predictions(spans)
    predictions['line_items'] = reconcile_rows(predictions['line_items'])
    return predictions, errors, pages


def attempt(archive, method, settings, predict, request, reply):
    docid, run_id = request['docid'], request['run_id']
    start = perf_counter()
    pdf_sha, ocr, pages = None, None, []
    try:
        ocr = decode_ocr(archive.read(f'ocr/{docid}.json'))
        pages = ['failed'] * len(ocr.pages)
        pdf = archive.read(f'pdfs/{docid}.pdf')
        pdf_sha = hashlib.sha256(pdf).hexdigest()
        predictions, errors, pages = predict(pdf, ocr)
    except (OSError, RuntimeError, ValueError, KeyError) as error:
        print(f'Document extraction failed ({type(error).__name__}).', file=sys.stderr)
        predictions = empty_predictions()
        errors = [issue('DOCUMENT_EXTRACTION_FAILED', 'Document extraction failed.')]
    record = extraction(
        docid, run_id, method, settings, predictions, errors, pages, pdf_sha,
        ocr.input_sha256 if ocr else None,
    )
    extraction_seconds = perf_counter() - start
    reply({'extraction_seconds': extraction_seconds})
    start = perf_counter()
    payload = json.dumps(validate_extraction(record), ensure_ascii=True, allow_nan=False)
    return {
        'record_json': payload, 'extraction_seconds': extraction_seconds,
        'validation_serialization_seconds': perf_counter() - start,
    }


def serve(method, settings, threads, reply):
    if method == 'layoutlmv3':
        import torch

        from research.model.layoutlmv3_invoice import InvoiceLayoutLMv3

        torch.set_num_threads(threads)
        torch.set_num_interop_threads(1)
        tokenizer, processor = processors()
        model = InvoiceLayoutLMv3.from_finetuned_weights(ROOT / settings['checkpoint']).eval()

        def predict(pdf, ocr):
            return predict_model(pdf, ocr, model, tokenizer, processor, settings['overlap'])
    else:
        def predict(_pdf, ocr):
            predictions = {'header_fields': extract_headers(ocr), 'line_items': extract_line_items(ocr)}
            return predictions, [], ['completed'] * len(ocr.pages)

    with ZipFile(ARCHIVE) as archive:
        reply({'ready': True})
        for line in sys.stdin:
            reply(attempt(archive, method, settings, predict, json.loads(line), reply))


def main():
    method, path = sys.argv[1:]
    with open(path, encoding='utf-8') as manifest:
        plan = json.load(manifest)
    protocol = sys.stdout
    with redirect_stdout(sys.stderr):
        serve(
            method, plan['methods'][method], plan['resource_budget']['threads'],
            lambda payload: print(json.dumps(payload, ensure_ascii=True), file=protocol, flush=True),
        )


if __name__ == '__main__':
    main()
