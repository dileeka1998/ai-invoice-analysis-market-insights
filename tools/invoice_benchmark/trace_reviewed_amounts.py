"""Trace reviewed source spans through three saved LayoutLMv3 experiment runs."""
from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
from io import BytesIO
from pathlib import Path

from PIL import Image

from contracts.validate import validate_extraction
from research.data.invoice_labels import AMOUNT
from research.data.shared_ocr import covering_box
from research.model.layoutlmv3_inputs import tokenize_text_page
from research.model.layoutlmv3_output import assemble_predictions, model_record
from research.model.layoutlmv3_reconcile import reconcile_rows
from research.model.layoutlmv3_targets import FIELD_TYPES, first_subword_positions
from research.model.layoutlmv3_windows import DEFAULT_OVERLAP, predict_page
from research.model.train_invoice_model import ROOT, processors, sha256_file, write_json
from services.extraction.ocr import page_images
from services.extraction.predictions import initial_record

from .corpus import MEDIA_TYPES, checked_path, read_json, verified_bytes
from .export_ipp import amount, export_record
from .model_amount_columns import resolve_model_amount_columns
from .quantity_trial import unpack_ocr


TAGS = ('O', 'B', 'I')
AMOUNT_COLUMN = FIELD_TYPES.index(AMOUNT)
FOLLOWUP = ROOT / '.local-runs/layoutlmv3-amount-followup'


def load_cases(corpus, batch, selected):
    manifest = corpus / 'manifest.json'
    if sha256_file(manifest) != batch['manifest_sha256'] or batch['scope'] != 'development only':
        raise ValueError('Expected the pinned development manifest and reviewed labels.')
    entries = {entry['doc_id']: entry for entry in read_json(manifest)['documents']}
    documents = {doc['doc_id']: doc for doc in batch['documents']}
    for doc_id in selected or documents:
        doc = documents[doc_id]
        entry = entries[doc_id]
        if doc['source_sha256'] != entry['sha256']:
            raise ValueError(f'Source fingerprint differs for {doc_id}.')
        path = checked_path(corpus / 'documents', Path(entry['file']).name)
        content = verified_bytes(path, entry['sha256'])
        ocr = unpack_ocr({'pages': doc['ocr_pages'], 'input_sha256': doc['ocr_sha256']})
        yield doc_id, doc, content, MEDIA_TYPES[path.suffix.lower()], ocr


def overlaps(source, target):
    left, top, right, bottom = source
    x0, y0, x1, y1 = target
    return left < x1 and x0 < right and top < y1 and y0 < bottom


def amount_fields(rows, page, bbox):
    return [
        (index, field) for index, row in enumerate(rows)
        for field in row['fields']
        if field['fieldtype'] == AMOUNT and field['source']['page_index'] == page
        and overlaps(field['source']['bbox'], bbox)
    ]


def trace_span(annotation, ocr, probabilities, spans, grouped, reconciled, resolved, exported):
    page, box, indices = annotation['page'], annotation['bbox'], annotation['word_indices']
    text = annotation['printed']
    words = ocr.pages[page]
    selected = tuple(words[i] for i in indices)
    if ' '.join(w.text for w in selected) != text or list(covering_box([w.bbox for w in selected])) != box:
        raise ValueError('Reviewed amount words or source box differ from cached OCR.')
    word_probs = [probabilities[page][i][AMOUNT_COLUMN] for i in indices]
    tags = ''.join(TAGS[max(range(len(row)), key=row.__getitem__)] for row in word_probs)
    nearby = [span for span in spans if span.fieldtype == AMOUNT and span.page_index == page
              and overlaps(covering_box([w.bbox for w in span.words]), box)]
    grouped_fields = amount_fields(grouped, page, box)
    reconciled_fields = amount_fields(reconciled, page, box)
    resolved_fields = [
        (index, field) for index, row in enumerate(resolved['lineItems']) for field in row['fields']
        if field['label'] == AMOUNT and field['source']['pageIndex'] == page
        and overlaps(field['source']['bbox'], box)
    ]
    expected_amount = amount(text)
    export_rows = []
    for index in sorted({index for index, _ in resolved_fields}):
        fields = [
            {'value': field.get('printedValue', field['value']), 'source': field['source']}
            for field in resolved['lineItems'][index]['fields']
            if field['label'] == AMOUNT and field['value'].strip()
        ]
        export_rows.append({'row_index': index, 'value': exported['line_items'][index]['amount'],
                            'amount_fields': fields,
                            'conflicting_amount_values': len({field['value'] for field in fields}) > 1})
    amount_exported = expected_amount is not None and any(row['value'] == expected_amount for row in export_rows)
    return {
        'line': annotation['line'], 'page': page, 'printed': text, 'expected_amount': expected_amount,
        'winning_tags': tags, 'expected_tags': 'B' + 'I' * (len(indices) - 1),
        'word_tag_probabilities': word_probs,
        'overlapping_decoded_amounts': [' '.join(w.text for w in span.words) for span in nearby],
        'exact_decoded_span': any(span.words == selected for span in nearby),
        'exact_grouped_field': any(field['source']['bbox'] == box and field['text'] == text
                                   for _, field in grouped_fields),
        'exact_reconciled_field': any(field['source']['bbox'] == box and field['text'] == text
                                      for _, field in reconciled_fields),
        'overlapping_export_rows': export_rows,
        'amount_exported_at_source': amount_exported,
        'blocked_by_competing_amount_values': not amount_exported and any(
            row['value'] is None and row['conflicting_amount_values'] for row in export_rows
        ),
    }


def trace_invoice(extractor, case, revision, *, include_quantity=False):
    doc_id, doc, content, media_type, ocr = case
    spans, probabilities = [], {}
    for page, ((png, _, _), words) in enumerate(zip(page_images(content, media_type), ocr.pages, strict=True)):
        if not words:
            continue
        encoding = tokenize_text_page(extractor.tokenizer, words)
        with Image.open(BytesIO(png)) as image:
            pixels = extractor.processor(image, return_tensors='pt')['pixel_values']
        window_logits = []

        def record_logits(**inputs):
            logits = extractor.model(**inputs)
            window_logits.append(logits[0])
            return logits

        page_spans, trace = predict_page(record_logits, encoding, words, pixels, page, DEFAULT_OVERLAP)
        spans.extend(page_spans)
        positions = first_subword_positions(encoding.word_ids(), len(words))
        probabilities[page] = [
            window_logits[owner][position - trace['windows'][owner]['start_token']].softmax(dim=-1).tolist()
            for position, owner in zip(positions, trace['word_owners'], strict=True)
        ]
    predictions = assemble_predictions(spans)
    grouped = predictions['line_items']
    reconciled = reconcile_rows(grouped)
    predictions['line_items'] = reconciled
    raw = model_record(doc_id, doc_id, content, ocr, predictions, 'app-layoutlmv3-tesseract-v1',
                       'Offline development trace.', 'No supported invoice fields were found.',
                       model_revision=extractor.revision)
    raw['data_origin'] = 'user_upload'
    raw['document']['media_type'] = media_type
    raw['method']['ocr'].update(engine='Tesseract (eng)', revision=revision)
    record = initial_record(validate_extraction(raw), ocr)
    resolved, _ = resolve_model_amount_columns(record, ocr, include_quantity=include_quantity)
    exported = export_record(resolved)
    reviewed = [
        trace_span(annotation, ocr, probabilities, spans, grouped, reconciled, resolved, exported)
        for annotation in doc['amount_annotations']
    ]
    return reviewed, exported


def summarize(reviewed):
    counts = Counter()
    for row in reviewed:
        counts['reviewed'] += 1
        counts['correct_token_tags'] += row['winning_tags'] == row['expected_tags']
        counts['every_word_tagged_as_amount'] += 'O' not in row['winning_tags']
        for stage in ('exact_decoded_span', 'exact_grouped_field', 'exact_reconciled_field',
                      'amount_exported_at_source', 'blocked_by_competing_amount_values'):
            counts[stage] += row[stage]
    return dict(counts)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--corpus', type=Path, required=True)
    parser.add_argument('--reviewed', type=Path, required=True)
    parser.add_argument('--reference', type=Path, required=True, help='Saved reference app-predictions.json.')
    parser.add_argument('--control', type=Path, required=True, help='Saved control app-predictions.json.')
    parser.add_argument('--mixed', type=Path, required=True, help='Saved mixed app-predictions.json.')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--doc-id', action='append')
    args = parser.parse_args()
    if args.output.exists():
        parser.error('Choose a new report path.')

    import torch
    from research.model.layoutlmv3_invoice import InvoiceLayoutLMv3
    from types import SimpleNamespace

    torch.set_num_threads(4)
    batch = read_json(args.reviewed)
    cases = list(load_cases(args.corpus, batch, args.doc_id))
    candidate = read_json(ROOT / '.local-runs/layoutlmv3-checkpoint-study/candidate-600.json')['methods']['layoutlmv3']
    checkpoint = ROOT / candidate['checkpoint']
    if sha256_file(checkpoint) != candidate['checkpoint_sha256']:
        raise ValueError('Starting checkpoint fingerprint differs from the selected reference.')
    checkpoints = {'reference': checkpoint} | {
        name: FOLLOWUP / f'{name}-1' / 'invoice-model.safetensors' for name in ('control', 'mixed')
    }
    tokenizer, processor = processors()
    methods = {}
    with torch.inference_mode():
        for name, checkpoint in checkpoints.items():
            report_path = getattr(args, name)
            saved = read_json(report_path)
            revision = f'sha256:{sha256_file(checkpoint)}'
            if (revision != saved['checkpoint_revision'] or saved['manifest_sha256'] != batch['manifest_sha256']
                    or 'amount_column_resolution_rows' not in saved):
                raise ValueError(f'Checkpoint, resolver, or manifest differs from the saved {name} run.')
            extractor = SimpleNamespace(model=InvoiceLayoutLMv3.from_finetuned_weights(checkpoint).eval(),
                                        tokenizer=tokenizer, processor=processor, revision=revision)
            traces = {}
            for case in cases:
                doc_id = case[0]
                rows, exported = trace_invoice(extractor, case, batch['ocr_revision'])
                traces[doc_id] = {'summary': summarize(rows), 'rows': rows,
                                  'line_items_reproduced': exported['line_items'] == saved['documents'][doc_id]['line_items']}
                print(f'{name}: traced {doc_id}.', flush=True)
            del extractor
            totals = summarize(row for trace in traces.values() for row in trace['rows'])
            methods[name] = {'checkpoint_revision': revision, 'benchmark_report_sha256': sha256_file(report_path),
                             'summary': totals, 'documents': traces}
            print(f'{name}: {totals}', flush=True)
    write_json(args.output, {'scope': 'reviewed development documents', 'reviewed_sha256': sha256_file(args.reviewed),
                             'manifest_sha256': batch['manifest_sha256'], 'ocr_revision': batch['ocr_revision'],
                             'methods': methods})


if __name__ == '__main__':
    main()
