"""Run an offline quantity-suggestion trial on representative app uploads."""
import argparse
from collections import Counter
from dataclasses import asdict
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from subprocess import check_output
from time import monotonic
from types import SimpleNamespace

from research.data.invoice_labels import AMOUNT, DESCRIPTION, QUANTITY
from research.data.prepare_docile_pilot import ROOT, write_json
from research.data.shared_ocr import SharedOCR, Word

from .corpus import MEDIA_TYPES, fixtures, read_json, verified_bytes
from .scoring import decimal, score_rows, text


PUBLIC_CASES = ('clean-us-landscape', 'multipage-2p-us-2', 'scan-grayscale-scan-severe', 'photo-low-res-severe')
PRIVATE_CASES = ('local-wrapped-3', 'local-shaded-4')
# Transcribed from the pinned source PDFs in the benchmark answer-key row order.
PDF_QUANTITIES = {
    'clean-us-landscape': (8, 3, 1, 2, 4, 6),
    'multipage-2p-us-2': (8, 4, 4, 18, 10, 6, 6, 10, 2, 3, 29, 5, 12, 45, 3, 10, 6, 7, 11, 1, 7, 10, 6, 4),
}


def workload(args):
    public = {case['doc_id']: (case, path) for case, path in fixtures(args.cache, 'holdout', False, None, None)}
    private = {case['doc_id']: (case, path) for case, path in fixtures(
        args.cache, 'regression', False, args.private_answers, args.private_dir,
    ) if case['doc_id'] in PRIVATE_CASES}
    for case_id in (*PUBLIC_CASES, *PRIVATE_CASES):
        case, path = (public | private)[case_id]
        yield case, path, verified_bytes(path, case['sha256'])


def time_limit(seconds):
    return monotonic() + seconds if seconds else float('inf')


def check_time(deadline):
    if monotonic() >= deadline:
        raise TimeoutError('Trial exceeded the runtime limit. Use --seconds 0 if running manually.')


def collect_ocr(args):
    from services.extraction.image_table_recovery import recover_image_table
    from services.extraction.numbered_tables import numbered_table_rows
    from services.extraction.ocr import read_upload
    from services.extraction.pdf_text_tables import recover_pdf_text_rows
    from services.extraction.predictions import extract, initial_record

    deadline = time_limit(args.seconds)
    revision = check_output(['tesseract', '--version'], text=True).splitlines()[0]
    cases = {}
    for case, path, content in workload(args):
        check_time(deadline)
        started = monotonic()
        case_id = case['doc_id']
        job = SimpleNamespace(id=case_id, content=content, sha256=case['sha256'], media_type=MEDIA_TYPES[path.suffix.lower()])
        job_deadline = min(deadline, started + 120)
        ocr = read_upload(content, job.media_type, job_deadline)
        raw = extract(job, job_deadline, revision, ocr=ocr)
        app = initial_record(raw, ocr)
        if rows := numbered_table_rows(job, ocr, app['lineItems'], job_deadline):
            app['lineItems'] = rows
        app['lineItems'] = recover_image_table(job, app['lineItems'], job_deadline, ocr=ocr)
        app['lineItems'] = recover_pdf_text_rows(job, app, job_deadline)
        cases[case_id] = {'input_sha256': job.sha256, 'ocr': asdict(ocr), 'app_rows': app['lineItems'],
                          'seconds': round(monotonic() - started, 3)}
        print(f'App OCR and rules complete for {case_id}.', flush=True)
    write_json(args.stage / 'ocr.json', {'tesseract': revision, 'cases': cases})


def unpack_ocr(data):
    pages = tuple(tuple(Word(word['text'], tuple(word['bbox']), word['line_index']) for word in page)
                  for page in data['pages'])
    return SharedOCR(pages, data['input_sha256'])


def infer(args):
    import torch
    from PIL import Image

    from contracts.validate import validate_extraction
    from research.model.layoutlmv3_inputs import tokenize_text_page
    from research.model.layoutlmv3_invoice import InvoiceLayoutLMv3
    from research.model.layoutlmv3_output import assemble_predictions, model_record
    from research.model.layoutlmv3_reconcile import reconcile_rows
    from research.model.layoutlmv3_windows import DEFAULT_OVERLAP, predict_page
    from research.model.train_invoice_model import private_run, processors, verified_checkpoint
    from services.extraction.ocr import page_images
    from services.extraction.predictions import initial_record

    deadline = time_limit(args.seconds)
    input_path = args.stage / 'ocr.json'
    cached = read_json(input_path)
    lock = read_json(ROOT / '.local-runs/layoutlmv3-checkpoint-study/candidate-600.json')['methods']['layoutlmv3']
    checkpoint, training = verified_checkpoint(private_run(Path(lock['checkpoint']).parent))
    if training['completed_steps'] != 600 or training['checkpoint_sha256'] != lock['checkpoint_sha256']:
        raise ValueError('Trial requires the selected 600-update checkpoint.')
    torch.set_num_threads(4)
    tokenizer, processor = processors()
    model = InvoiceLayoutLMv3.from_finetuned_weights(checkpoint).eval()
    cases = {}
    for case, path, content in workload(args):
        check_time(deadline)
        started = monotonic()
        case_id = case['doc_id']
        source = cached['cases'][case_id]
        if source['input_sha256'] != case['sha256']:
            raise ValueError('Cached app OCR was generated for a different upload.')
        ocr = unpack_ocr(source['ocr'])
        media_type = MEDIA_TYPES[path.suffix.lower()]
        spans = []
        with torch.inference_mode():
            for index, ((png, _, _), words) in enumerate(zip(page_images(content, media_type), ocr.pages, strict=True)):
                check_time(deadline)
                if words:
                    encoding = tokenize_text_page(tokenizer, words)
                    with Image.open(BytesIO(png)) as image:
                        pixels = processor(image, return_tensors='pt')['pixel_values']
                    page_spans, _ = predict_page(model, encoding, words, pixels, index, DEFAULT_OVERLAP)
                    spans.extend(page_spans)
        predictions = assemble_predictions(spans)
        predictions['line_items'] = reconcile_rows(predictions['line_items'])
        raw = model_record(case_id, case_id, content, ocr, predictions, 'app-upload-quantity-trial-v1',
                           'Offline model evaluation on application OCR.', 'No invoice fields emitted.',
                           model_revision=f"sha256:{lock['checkpoint_sha256']}")
        raw['data_origin'] = 'user_upload'
        raw['document']['media_type'] = media_type
        raw['method']['ocr'].update(engine='Tesseract (eng)', revision=cached['tesseract'])
        validate_extraction(raw)
        cases[case_id] = {'record': raw, 'rows': initial_record(raw, ocr)['lineItems'],
                          'seconds': round(monotonic() - started, 3)}
        print(f'LayoutLMv3 complete for {case_id}.', flush=True)
    write_json(args.stage / 'model.json', {'ocr_sha256': sha256(input_path.read_bytes()).hexdigest(),
                                          'checkpoint_sha256': lock['checkpoint_sha256'], 'cases': cases})


def expected_rows(case):
    rows = case['expected']['lines']
    planned = PDF_QUANTITIES.get(case['doc_id'])
    if planned is None:
        return rows
    return [dict(row, quantity=quantity) for row, quantity in zip(rows, planned, strict=True)]


def classify_suggestions(suggestions, model_rows, expected):
    by_id = {row['id']: row for row in model_rows}
    associations = []
    for item in suggestions:
        anchors = {field['label']: field['value'] for field in by_id[item.line_item_id]['fields']
                   if field['label'] in (AMOUNT, DESCRIPTION)
                   and sum(other['label'] == field['label'] for other in by_id[item.line_item_id]['fields']) == 1}
        description = text(anchors.get(DESCRIPTION))
        amount = decimal(anchors.get(AMOUNT))
        matching_sets = []
        if description:
            matches = {index for index, row in enumerate(expected) if text(row.get('description')) == description}
            if matches:
                matching_sets.append(matches)
        if amount is not None:
            matches = {index for index, row in enumerate(expected)
                       if amount in {decimal(value) for value in [row.get('amount'), *(row.get('alt_amounts') or [])]}}
            if matches:
                matching_sets.append(matches)
        matches = set.intersection(*matching_sets) if matching_sets else set()
        associations.append((item, next(iter(matches)) if len(matches) == 1 else None))
    claims = Counter(index for _, index in associations if index is not None)
    counts = Counter()
    for item, index in associations:
        answer = decimal(expected[index].get('quantity')) if index is not None else None
        if answer is None or claims[index] != 1:
            counts['unverified'] += 1
        elif decimal(item.text) == answer:
            counts['correct'] += 1
        else:
            counts['incorrect'] += 1
    return counts


def score(args):
    from tools.docile_lir_compare import fields
    from tools.evaluate_lir_cell_reconstruction import proposed_cells

    cached_path = args.stage / 'ocr.json'
    cached = read_json(cached_path)
    model = read_json(args.stage / 'model.json')
    if model['ocr_sha256'] != sha256(cached_path.read_bytes()).hexdigest():
        raise ValueError('Model and app records must use the same cached OCR inputs.')
    totals = {method: Counter() for method in ('app', 'layoutlmv3', 'quantity_only', 'suggestions')}
    results = []
    for case, _, _ in workload(args):
        case_id = case['doc_id']
        source = cached['cases'][case_id]
        output = model['cases'][case_id]
        if source['input_sha256'] != case['sha256'] or output['record']['document']['source_sha256'] != case['sha256']:
            raise ValueError('A scored case differs from the trial inputs.')
        rows = output['rows']
        expected = expected_rows(case)
        proposals = [field for _, field in proposed_cells(fields(output['record'], case_id),
                                                          unpack_ocr(source['ocr']).pages, targets=(QUANTITY,))]
        by_row = {field.line_item_id: field for field in proposals}
        candidate = [{**row, 'fields': [*row['fields'], {'label': QUANTITY, 'value': by_row[row['id']].text}]}
                     if row['id'] in by_row else row for row in rows]
        metrics = {'app': score_rows(expected, source['app_rows']), 'layoutlmv3': score_rows(expected, rows),
                   'quantity_only': score_rows(expected, candidate),
                   'suggestions': classify_suggestions(proposals, rows, expected)}
        for method, counts in metrics.items():
            totals[method].update(counts)
        results.append({'id': case_id, 'quantities_in_answer_key': sum(row.get('quantity') not in (None, '') for row in expected),
                        'metrics': metrics, 'ocr_and_app_seconds': source['seconds'], 'model_seconds': output['seconds']})
        print(f'{case_id}: {len(proposals)} quantity suggestions, {dict(metrics["suggestions"])}.')
    write_json(args.stage / 'report.json', {'tesseract': cached['tesseract'], 'checkpoint_sha256': model['checkpoint_sha256'],
                                           'totals': totals, 'cases': results})
    for method, metrics in totals.items():
        print(f'{method}: {dict(metrics)}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('step', choices=('ocr', 'infer', 'score'))
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--private-dir', type=Path, required=True)
    parser.add_argument('--private-answers', type=Path, required=True)
    parser.add_argument('--stage', type=Path, required=True)
    parser.add_argument('--seconds', type=int, default=240, help='Runtime limit in seconds. Use 0 for no limit.')
    args = parser.parse_args()
    if args.seconds < 0:
        parser.error('--seconds must be nonnegative')
    {'ocr': collect_ocr, 'infer': infer, 'score': score}[args.step](args)
