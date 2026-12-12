"""Fine-tune the invoice head on fitting pages and predict a fixed tuning sample."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
from importlib.metadata import version
import json
import math
from pathlib import Path
import random
from tempfile import TemporaryDirectory
from time import perf_counter
from uuid import uuid4
from zipfile import BadZipFile, ZipFile

from contracts.validate import validate_extraction
from research.baseline.run_invoice_baseline import ARCHIVE, development_ids
from research.data.audit_docile_splits import MANIFESTS, read_ids
from research.data.prepare_docile_pilot import ROOT, write_json
from research.data.run_layoutlmv3_pilot import peak_working_set_bytes
from research.data.shared_ocr import PREPARATION, decode_ocr
from research.model.layoutlmv3_inputs import MODEL_DIR, MODEL_ID, REVISION, encode_text_page, pdf_page_image
from research.model.layoutlmv3_output import assemble_predictions, decode_page, model_record
from research.model.layoutlmv3_targets import FIELD_TYPES, token_targets, word_targets

RUN_ROOT = ROOT / '.local-runs' / 'model02'
CONFIGURATION = 'model02-cpu-bio-v1'
SEED = 20261208
LEARNING_RATE = 5e-5
TAG_WEIGHTS = (1.0, 12.0, 12.0)
MEMORY_LIMIT = 6 * 1024**3


def sha256_file(path: Path) -> str:
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def verify_archive() -> str:
    audit_path = ARCHIVE.parent / 'evaluation-v1' / 'audit.json'
    audit = json.loads(audit_path.read_bytes())
    digest = sha256_file(ARCHIVE)
    if audit['status'] != 'frozen' or digest != audit['archive_sha256']:
        raise ValueError('Archive fingerprint differs from the frozen DATA-04 input.')
    for split in ('fitting', 'tuning', 'pilot', 'reserved'):
        values = read_ids((PREPARATION / 'manifests' / f'{MANIFESTS[split]}.json').read_bytes(), split)
        fingerprint = hashlib.sha256('\n'.join(sorted(values)).encode()).hexdigest()
        if fingerprint != audit['development_manifest_sha256'][split]:
            raise ValueError(f'{split} manifest differs from the frozen DATA-04 input.')
    return digest


def private_run(path: Path) -> Path:
    resolved = path.resolve()
    if resolved.parent != RUN_ROOT.resolve() or not resolved.is_dir():
        raise ValueError('Choose an existing MODEL-02 run directory.')
    return resolved


def ordered_ids(ids: list[str], seed: int) -> list[str]:
    ordered = sorted(ids)
    random.Random(seed).shuffle(ordered)
    return ordered


def eligible_pages(archive: ZipFile, ids: list[str], tokenizer, seed: int):
    for document_id in ordered_ids(ids, seed):
        ocr = decode_ocr(archive.read(f'ocr/{document_id}.json'))
        if len(ocr.pages) != 1:
            continue
        encoding = encode_text_page(tokenizer, ocr.pages[0])
        if encoding is not None:
            yield document_id, ocr, encoding


def page_inputs(archive, document_id, ocr, encoding, processor):
    pdf = archive.read(f'pdfs/{document_id}.pdf')
    image = pdf_page_image(pdf, page_index=0, expected_pages=len(ocr.pages))
    return pdf, {**encoding, **processor(image, return_tensors='pt')}


def processors():
    from transformers import LayoutLMv3ImageProcessor, LayoutLMv3TokenizerFast

    tokenizer = LayoutLMv3TokenizerFast.from_pretrained(MODEL_DIR, local_files_only=True)
    processor = LayoutLMv3ImageProcessor.from_pretrained(MODEL_DIR, local_files_only=True, apply_ocr=False)
    return tokenizer, processor


def train(steps: int, minutes: int, threads: int) -> tuple[Path, dict]:
    import torch
    from safetensors.torch import save_model

    from research.model.layoutlmv3_invoice import InvoiceLayoutLMv3, field_loss

    torch.set_num_threads(threads)
    torch.manual_seed(SEED)
    tokenizer, processor = processors()
    archive_hash = verify_archive()
    model = InvoiceLayoutLMv3.from_local_checkpoint()
    model.train()
    optimizer = torch.optim.AdamW(model.parameters(), lr=LEARNING_RATE, foreach=False)
    weights = torch.tensor(TAG_WEIGHTS)
    used, losses = [], []
    coverage = Counter()
    stop_reason = 'step_budget'
    start = perf_counter()
    with ZipFile(ARCHIVE) as archive:
        fitting, _ = development_ids(PREPARATION, archive)
        for document_id, ocr, encoding in eligible_pages(archive, fitting, tokenizer, SEED):
            if perf_counter() - start >= minutes * 60:
                stop_reason = 'time_budget'
                break
            annotation = json.loads(archive.read(f'annotations/{document_id}.json'))
            if annotation['metadata']['page_count'] != 1:
                raise ValueError('Annotation and OCR page counts differ.')
            fields = annotation['field_extractions'] + annotation['line_item_extractions']
            labels = word_targets(ocr.pages[0], fields, page_index=0)
            targets = torch.tensor([token_targets(labels.tags, encoding.word_ids())], dtype=torch.long)
            _, inputs = page_inputs(archive, document_id, ocr, encoding, processor)

            optimizer.zero_grad(set_to_none=True)
            loss = field_loss(model(**inputs), targets, weights)
            loss_value = loss.item()
            if not math.isfinite(loss_value):
                raise ValueError('Fine-tuning loss is not finite.')
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0, error_if_nonfinite=True)
            optimizer.step()
            if peak_working_set_bytes() > MEMORY_LIMIT:
                raise ValueError('CPU process exceeded the configured working-set budget.')
            used.append(document_id)
            losses.append(loss_value)
            coverage.update(labels.matched_annotations)
            if len(used) % 8 == 0:
                print(f'Completed {len(used)}/{steps} fitting updates.', flush=True)
            if len(used) == steps:
                break
        else:
            stop_reason = 'eligible_pages_exhausted'
    elapsed = perf_counter() - start
    if not used:
        raise ValueError('No complete fitting update was available within the run budget.')

    RUN_ROOT.mkdir(parents=True, exist_ok=True)
    run_dir = RUN_ROOT / f'model02-{uuid4().hex}'
    with TemporaryDirectory(dir=RUN_ROOT) as temporary:
        staged = Path(temporary) / 'run'
        staged.mkdir()
        checkpoint = staged / 'invoice-model.safetensors'
        save_model(model, checkpoint)
        summary = {
            'configuration_id': CONFIGURATION, 'base_model': f'{MODEL_ID}@{REVISION}',
            'base_weights_sha256': sha256_file(MODEL_DIR / 'model.safetensors'),
            'archive_sha256': archive_hash, 'checkpoint_sha256': sha256_file(checkpoint),
            'seed': SEED, 'threads': threads, 'device': 'CPU', 'batch_size': 1,
            'optimizer': 'AdamW', 'learning_rate': LEARNING_RATE, 'tag_weights': TAG_WEIGHTS,
            'gradient_clip_norm': 1.0, 'requested_steps': steps, 'completed_steps': len(used),
            'time_limit_minutes': minutes, 'working_set_limit_bytes': MEMORY_LIMIT, 'stop_reason': stop_reason,
            'training_seconds': elapsed, 'peak_working_set_bytes': peak_working_set_bytes(),
            'field_types': FIELD_TYPES, 'aligned_annotations': dict(coverage),
            'mean_first_8_losses': sum(losses[:8]) / len(losses[:8]),
            'mean_last_8_losses': sum(losses[-8:]) / len(losses[-8:]),
            'packages': {name: version(name) for name in ('torch', 'transformers', 'safetensors', 'PyMuPDF', 'Pillow')},
        }
        write_json(staged / 'training.json', summary)
        write_json(staged / 'fitting_ids.json', used)
        write_json(staged / 'losses.json', losses)
        staged.rename(run_dir)
    return run_dir, summary


def verified_checkpoint(run_dir: Path) -> tuple[Path, dict]:
    training = json.loads((run_dir / 'training.json').read_bytes())
    checkpoint = run_dir / 'invoice-model.safetensors'
    if sha256_file(checkpoint) != training['checkpoint_sha256'] or verify_archive() != training['archive_sha256']:
        raise ValueError('Checkpoint or archive differs from the recorded training input.')
    if tuple(training['field_types']) != FIELD_TYPES or training['configuration_id'] != CONFIGURATION:
        raise ValueError('Checkpoint configuration or field order differs from the invoice model.')
    return checkpoint, training


def predict(run_dir: Path, documents: int, threads: int) -> dict:
    import torch

    from research.model.layoutlmv3_invoice import InvoiceLayoutLMv3

    output = run_dir / 'predictions'
    if output.exists():
        raise ValueError('This run already has tuning predictions.')
    checkpoint, training = verified_checkpoint(run_dir)

    torch.set_num_threads(threads)
    tokenizer, processor = processors()
    model = InvoiceLayoutLMv3.from_finetuned_weights(checkpoint).eval()
    ids = []
    checkpoint_revision = f"sha256:{training['checkpoint_sha256']}"
    with ZipFile(ARCHIVE) as archive, TemporaryDirectory(dir=run_dir) as temporary, torch.inference_mode():
        fitting, tuning = development_ids(PREPARATION, archive)
        trained = json.loads((run_dir / 'fitting_ids.json').read_bytes())
        if len(trained) != training['completed_steps'] or len(set(trained)) != len(trained) or not set(trained) <= set(fitting):
            raise ValueError('Recorded training IDs do not belong to fitting.')
        staged = Path(temporary) / 'predictions'
        for document_id, ocr, encoding in eligible_pages(archive, tuning, tokenizer, SEED + 1):
            pdf, inputs = page_inputs(archive, document_id, ocr, encoding, processor)
            probabilities = model(**inputs)[0].softmax(dim=-1).tolist()
            spans = decode_page(ocr.pages[0], encoding.word_ids(), probabilities, page_index=0)
            extraction = validate_extraction(model_record(
                f'{run_dir.name}-tuning-{len(ids)}', document_id, pdf, ocr, assemble_predictions(spans),
                CONFIGURATION, 'Bounded development checkpoint on the tuning split.',
                'No invoice fields were emitted.', model_revision=checkpoint_revision,
            ))
            write_json(staged / 'extractions' / f'{document_id}.json', extraction)
            ids.append(document_id)
            if len(ids) == documents:
                break
        if len(ids) != documents:
            raise ValueError('Too few tuning invoices fit the requested sample size.')
        summary = {
            'configuration_id': CONFIGURATION, 'split': 'tuning', 'documents': len(ids),
            'selection_seed': SEED + 1, 'threads': threads, 'checkpoint_sha256': training['checkpoint_sha256'],
            'archive_sha256': training['archive_sha256'], 'prediction_rule': 'BIO argmax per field',
        }
        write_json(staged / 'summary.json', summary)
        write_json(staged / 'tuning_ids.json', ids)
        staged.rename(output)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    training = commands.add_parser('train')
    training.add_argument('--steps', type=int, default=48)
    training.add_argument('--minutes', type=int, default=15)
    training.add_argument('--threads', type=int, default=4)
    inference = commands.add_parser('predict')
    inference.add_argument('--run-dir', type=Path, required=True)
    inference.add_argument('--documents', type=int, default=40)
    inference.add_argument('--threads', type=int, default=4)
    args = parser.parse_args()
    if args.threads < 1 or (args.command == 'train' and min(args.steps, args.minutes) < 1) or (
        args.command == 'predict' and args.documents < 1
    ):
        parser.error('Run limits must be positive.')
    try:
        if args.command == 'train':
            run_dir, result = train(args.steps, args.minutes, args.threads)
        else:
            run_dir = private_run(args.run_dir)
            result = predict(run_dir, args.documents, args.threads)
    except (BadZipFile, ValueError, OSError, KeyError, ImportError, RuntimeError) as error:
        parser.exit(1, f'Model run failed ({type(error).__name__}): {error}\n')
    print(f'Private run artifacts: {run_dir.relative_to(ROOT)}')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
