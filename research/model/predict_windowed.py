"""Run windowed LayoutLMv3 inference on development tuning invoices."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from uuid import uuid4
from zipfile import BadZipFile, ZipFile

from contracts.validate import validate_extraction
from research.baseline.run_invoice_baseline import development_ids
from research.data.prepare_docile_pilot import ROOT, write_json
from research.data.shared_ocr import PREPARATION, decode_ocr
from research.model.layoutlmv3_inputs import MAX_TOKENS, tokenize_text_page
from research.model.layoutlmv3_output import model_record
from research.model.layoutlmv3_windows import DEFAULT_OVERLAP, SPECIAL_TOKENS, plan_windows, predict_pdf
from research.model.train_invoice_model import (
    ARCHIVE, SEED, ordered_ids, private_run, processors, verified_checkpoint,
)

CONFIGURATION = 'model03-windowed-bio-v1'
RECONCILED_CONFIGURATION = 'model04-reconciled-bio-v1'
OUTPUT_ROOT = ROOT / '.local-runs' / 'model04'


def tuning_examples(archive, tuning: list[str], tokenizer) -> list[tuple[str, str]]:
    """Pick representatives by OCR shape before looking at any annotations."""
    selected = {}
    for document_id in ordered_ids(tuning, SEED + 1):
        ocr = decode_ocr(archive.read(f'ocr/{document_id}.json'))
        if len(ocr.pages) > 1:
            selected.setdefault('multi_page', document_id)
        elif ocr.pages[0]:
            encoded = tokenize_text_page(tokenizer, ocr.pages[0])
            kind = 'long_page' if encoded.input_ids.size(1) > MAX_TOKENS else 'short_page'
            selected.setdefault(kind, document_id)
        if len(selected) == 3:
            return [(selected[kind], kind) for kind in ('short_page', 'long_page', 'multi_page')]
    raise ValueError('Tuning did not contain the three requested representative shapes.')


def run(checkpoint_run: Path, ids: list[str], overlap: int, threads: int, reconcile: bool = True) -> tuple[Path, dict]:
    import torch

    from research.model.layoutlmv3_invoice import InvoiceLayoutLMv3

    plan_windows(0, overlap)
    checkpoint, training = verified_checkpoint(checkpoint_run)
    torch.set_num_threads(threads)
    tokenizer, processor = processors()
    model = InvoiceLayoutLMv3.from_finetuned_weights(checkpoint).eval()

    OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)
    config = RECONCILED_CONFIGURATION if reconcile else CONFIGURATION
    run_id = f'model04-{uuid4().hex}'
    destination = OUTPUT_ROOT / run_id
    reports = []
    start = perf_counter()
    with ZipFile(ARCHIVE) as archive, TemporaryDirectory(dir=OUTPUT_ROOT) as temporary:
        fitting, tuning = development_ids(PREPARATION, archive)
        trained = json.loads((checkpoint_run / 'fitting_ids.json').read_bytes())
        if len(trained) != training['completed_steps'] or len(set(trained)) != len(trained) or not set(trained) <= set(fitting):
            raise ValueError('Recorded training IDs do not belong to fitting.')
        if ids and (len(set(ids)) != len(ids) or not set(ids) <= set(tuning)):
            raise ValueError('Provide unique IDs from the frozen tuning split.')
        examples = [(document_id, 'selected') for document_id in ids] if ids else tuning_examples(archive, tuning, tokenizer)
        staged = Path(temporary) / 'run'
        for index, (document_id, kind) in enumerate(examples):
            pdf = archive.read(f'pdfs/{document_id}.pdf')
            ocr = decode_ocr(archive.read(f'ocr/{document_id}.json'))
            predictions, trace = predict_pdf(model, tokenizer, processor, pdf, ocr, overlap, reconcile=reconcile)
            record = validate_extraction(model_record(
                f'{run_id}-{index}', document_id, pdf, ocr, predictions, config,
                'Windowed development inference on the tuning split.',
                'No invoice fields were emitted.', model_revision=f"sha256:{training['checkpoint_sha256']}",
            ))
            write_json(staged / 'extractions' / f'{document_id}.json', record)
            write_json(staged / 'windows' / f'{document_id}.json', trace)
            reports.append({
                'sample': kind, 'pages': len(trace), 'ocr_words': sum(page['ocr_words'] for page in trace),
                'words_with_window': sum(len(page['word_owners']) for page in trace),
                'windows': sum(len(page['windows']) for page in trace),
                'unwindowed_max_tokens': max(
                    (page['content_tokens'] + SPECIAL_TOKENS for page in trace if page['content_tokens']), default=0,
                ),
                'largest_window': max(
                    (window['model_tokens'] for page in trace for window in page['windows']), default=0,
                ),
                'header_fields': len(predictions['header_fields']),
                'line_items': len(predictions['line_items']),
                'boundary_repairs': sum(len(page['boundary_repairs']) for page in trace),
                'duplicate_spans_removed': sum(page['duplicate_spans_removed'] for page in trace),
                'cross_page_rows': sum(
                    len({field['source']['page_index'] for field in row['fields']}) > 1
                    for row in predictions['line_items']
                ),
            })
        summary = {
            'configuration_id': config, 'archive_sha256': training['archive_sha256'],
            'checkpoint_sha256': training['checkpoint_sha256'], 'split': 'tuning',
            'max_model_tokens': MAX_TOKENS, 'overlap_tokens': overlap, 'threads': threads,
            'source_document_ids': [document_id for document_id, _ in examples], 'examples': reports,
            'validated_records': len(reports), 'elapsed_seconds': perf_counter() - start,
        }
        write_json(staged / 'summary.json', summary)
        staged.rename(destination)
    public_summary = {key: value for key, value in summary.items() if key != 'source_document_ids'}
    return destination, public_summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-dir', type=Path, required=True, help='Private MODEL-02 checkpoint run directory.')
    parser.add_argument('--document-id', action='append', default=[], help='Explicit tuning ID. Repeat to process multiple PDFs.')
    parser.add_argument('--overlap', type=int, default=DEFAULT_OVERLAP)
    parser.add_argument('--threads', type=int, default=4)
    parser.add_argument('--owner-only', action='store_true', help='Use the MODEL-03 comparison policy.')
    args = parser.parse_args()
    if args.threads < 1:
        parser.error('--threads must be positive.')
    try:
        destination, summary = run(
            private_run(args.run_dir), args.document_id, args.overlap, args.threads, reconcile=not args.owner_only,
        )
    except (BadZipFile, ValueError, OSError, KeyError, ImportError, RuntimeError) as error:
        parser.exit(1, f'Windowed inference failed ({type(error).__name__}): {error}\n')
    print(f'Private run artifacts: {destination.relative_to(ROOT)}')
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
