"""Check the evaluation CPU budgets on the private fitting pilot."""
import argparse
import json
from pathlib import Path
import platform
from time import perf_counter

from research.baseline.header_rules import extract_headers
from research.baseline.line_item_rules import extract_line_items
from research.data.run_layoutlmv3_pilot import peak_working_set_bytes
from research.data.shared_ocr import PREPARATION, fitting_pilot_ids, load_ocr
from research.model.layoutlmv3_windows import predict_pdf
from research.model.train_invoice_model import private_run, processors, verified_checkpoint

WARMUP_COUNT = 5
THREADS = 4


def measure(method: str, run: Path | None) -> dict:
    ids = fitting_pilot_ids(PREPARATION)
    if len(ids) <= WARMUP_COUNT:
        raise ValueError('The fitting pilot must have enough warm-up and measurement invoices.')
    checkpoint_hash = None
    start = perf_counter()
    if method == 'model':
        import torch

        from research.model.layoutlmv3_invoice import InvoiceLayoutLMv3

        checkpoint, training = verified_checkpoint(private_run(run))
        checkpoint_hash = training['checkpoint_sha256']
        torch.set_num_threads(THREADS)
        tokenizer, processor = processors()
        model = InvoiceLayoutLMv3.from_finetuned_weights(checkpoint).eval()
    startup = perf_counter() - start
    durations = []
    pilot = PREPARATION / 'pilot'
    for index, doc in enumerate(ids):
        started = perf_counter()
        ocr = load_ocr(pilot / 'ocr' / f'{doc}.json')
        pdf = (pilot / 'pdfs' / f'{doc}.pdf').read_bytes()
        if method == 'model':
            predict_pdf(model, tokenizer, processor, pdf, ocr)
        else:
            extract_headers(ocr)
            extract_line_items(ocr)
        if index >= WARMUP_COUNT:
            durations.append(perf_counter() - started)
    return {
        'method': method, 'checkpoint_sha256': checkpoint_hash, 'split': 'fitting-pilot',
        'warmup_documents': WARMUP_COUNT, 'measured_documents': len(durations),
        'threads': THREADS, 'startup_seconds': startup, 'max_document_seconds': max(durations),
        'peak_process_working_set_bytes': peak_working_set_bytes(),
        'platform': platform.platform(), 'processor': platform.processor(),
        'python': platform.python_version(), 'startup_boundary': 'method initialization inside worker',
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--method', choices=('rules', 'model'), required=True)
    parser.add_argument('--run-dir', type=Path)
    args = parser.parse_args()
    if args.method == 'model' and args.run_dir is None:
        parser.error('Provide the private MODEL-02 run for the model check.')
    print(json.dumps(measure(args.method, args.run_dir), indent=2))


if __name__ == '__main__':
    main()
