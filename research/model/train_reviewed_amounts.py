"""Warm-start LayoutLMv3 with DocILE fitting pages and masked, reviewed amount spans."""
from argparse import ArgumentParser
from collections import defaultdict
from hashlib import sha256
from io import BytesIO
from itertools import cycle
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from zipfile import ZipFile

from PIL import Image

from research.data.invoice_labels import AMOUNT
from research.data.shared_ocr import Word, covering_box, read_bbox
from research.model.layoutlmv3_inputs import tokenize_text_page
from research.model.layoutlmv3_targets import BEGIN, FIELD_TYPES, IGNORE, INSIDE, first_subword_positions
from research.model.layoutlmv3_targets import token_targets, word_targets
from research.model.layoutlmv3_windows import plan_windows
from research.model.train_invoice_model import (
    ARCHIVE, MEMORY_LIMIT, PREPARATION, ROOT, SEED, TAG_WEIGHTS, development_ids, eligible_pages,
    page_inputs, peak_working_set_bytes, private_run, processors, sha256_file, verified_checkpoint, write_json,
)
from services.extraction.ocr import page_images


CANDIDATE = ROOT / '.local-runs/layoutlmv3-checkpoint-study/candidate-600.json'
AMOUNT_COLUMN = FIELD_TYPES.index(AMOUNT)
MEDIA_TYPES = {'.pdf': 'application/pdf', '.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg'}
REVIEW_WEIGHT = .25
LEARNING_RATE = 1e-5


def masked_windows(tokenizer, words, spans):
    encoding = tokenize_text_page(tokenizer, words)
    word_ids = encoding.word_ids()
    positions = [position - 1 for position in first_subword_positions(word_ids, len(words))]
    windows = plan_windows(len(word_ids) - 2)
    assigned = defaultdict(dict)
    for indices in spans:
        start = positions[indices[0]]
        next_word = indices[-1] + 1
        stop = positions[next_word] if next_word < len(positions) else len(word_ids) - 2
        compatible = [window for window in windows if window.start <= start and stop <= window.stop]
        if not compatible:
            raise ValueError('A reviewed span cannot fit whole in any text window.')
        window = max(compatible, key=lambda candidate: min(start - candidate.start, candidate.stop - stop))
        for offset, index in enumerate(indices):
            token = positions[index] - window.start + 1
            assigned[window][token] = BEGIN if offset == 0 else INSIDE
    for window, labels in assigned.items():
        targets = [[IGNORE] * len(FIELD_TYPES) for _ in range(window.model_tokens)]
        for position, tag in labels.items():
            targets[position][AMOUNT_COLUMN] = tag
        yield encoding, window, targets


def reviewed_examples(batch, corpus, tokenizer, processor):
    """Validate recorded source words and prepare supervised windows from development pages."""
    if batch['scope'] != 'development only':
        raise ValueError('Expected reviewed development labels.')
    manifest = (corpus / 'manifest.json').read_bytes()
    if sha256(manifest).hexdigest() != batch['manifest_sha256']:
        raise ValueError('Reviewed labels and training corpus manifest differ.')
    documents = {doc['doc_id']: doc for doc in json.loads(manifest)['documents']}
    seen = set()
    for doc in batch['documents']:
        doc_id = doc['doc_id']
        item = documents[doc_id]
        if doc_id in seen or item['file'] != doc['file'] or item['sha256'] != doc['source_sha256']:
            raise ValueError(f'Unexpected reviewed document {doc_id}.')
        seen.add(doc_id)
        relative = Path(doc['file'])
        if len(relative.parts) != 2 or relative.parts[0] != 'documents' or relative.name in {'.', '..'}:
            raise ValueError('Expected an invoice filename in the corpus documents directory.')
        path = corpus / relative
        content = path.read_bytes()
        if sha256(content).hexdigest() != doc['source_sha256']:
            raise ValueError(f'Source fingerprint differs for {doc_id}.')
        spans = defaultdict(list)
        used = set()
        for field in doc['amount_annotations']:
            index = field['page']
            indices = field['word_indices']
            if field['fieldtype'] != AMOUNT or not 0 <= index < len(doc['ocr_pages']):
                raise ValueError(f'Invalid reviewed field or page for {doc_id}.')
            if not indices or indices != list(range(indices[0], indices[-1] + 1)):
                raise ValueError(f'Nonconsecutive reviewed words for {doc_id}.')
            if indices[0] < 0 or indices[-1] >= len(doc['ocr_pages'][index]):
                raise ValueError(f'Reviewed words are outside their page for {doc_id}.')
            keys = {(index, word) for word in indices}
            if used & keys:
                raise ValueError(f'Overlapping reviewed spans for {doc_id}.')
            used.update(keys)
            spans[index].append(field)
        pages = list(page_images(content, MEDIA_TYPES[path.suffix.lower()]))
        if len(pages) != len(doc['ocr_pages']):
            raise ValueError(f'Source and OCR page counts differ for {doc_id}.')
        for index, fields in spans.items():
            words = tuple(Word(w['text'], read_bbox(w['bbox']), w['line_index']) for w in doc['ocr_pages'][index])
            for field in fields:
                selected = [words[i] for i in field['word_indices']]
                if (' '.join(w.text for w in selected) != field['printed']
                        or covering_box([w.bbox for w in selected]) != tuple(field['bbox'])):
                    raise ValueError(f'Reviewed text or source box differs for {doc_id}.')
            with Image.open(BytesIO(pages[index][0])) as image:
                pixels = processor(image, return_tensors='pt')['pixel_values']
            for encoding, window, targets in masked_windows(tokenizer, words, [f['word_indices'] for f in fields]):
                yield f'{doc_id}/page-{index + 1}', encoding, window, targets, pixels


def train(args, checkpoint, examples, tokenizer, processor, metadata):
    import torch
    from safetensors.torch import save_model
    from research.model.layoutlmv3_invoice import InvoiceLayoutLMv3, field_loss

    torch.manual_seed(SEED)
    model = InvoiceLayoutLMv3.from_finetuned_weights(checkpoint).train()
    optimizer = torch.optim.AdamW(model.parameters(), lr=LEARNING_RATE, foreach=False)
    weights = torch.tensor(TAG_WEIGHTS)
    steps = args.steps or len(examples)
    original_ids, reviewed_ids, losses = [], [], []
    started = perf_counter()
    with ZipFile(ARCHIVE) as archive:
        fitting, _ = development_ids(PREPARATION, archive)
        original = eligible_pages(archive, fitting, tokenizer, SEED + 20)
        for step, reviewed in enumerate(cycle(examples), 1):
            document_id, ocr, encoding = next(original)
            data = json.loads(archive.read(f'annotations/{document_id}.json'))
            labels = word_targets(ocr.pages[0], data['field_extractions'] + data['line_item_extractions'], 0)
            targets = torch.tensor([token_targets(labels.tags, encoding.word_ids())], dtype=torch.long)
            _, inputs = page_inputs(archive, document_id, ocr, encoding, processor)
            optimizer.zero_grad(set_to_none=True)
            original_loss = field_loss(model(**inputs), targets, weights)
            original_loss.backward()

            reviewed_loss_value = None
            if not args.control:
                key, reviewed_encoding, window, reviewed_targets, pixels = reviewed
                inputs = {
                    name: torch.cat((tensor[:, :1], tensor[:, window.start + 1:window.stop + 1], tensor[:, -1:]), dim=1)
                    for name, tensor in reviewed_encoding.items()
                }
                with torch.random.fork_rng(devices=[]):
                    torch.manual_seed(SEED + step)
                    reviewed_loss = field_loss(model(**inputs, pixel_values=pixels),
                                               torch.tensor([reviewed_targets], dtype=torch.long), weights)
                    (REVIEW_WEIGHT * reviewed_loss).backward()
                reviewed_ids.append(key)
                reviewed_loss_value = reviewed_loss.item()
            original_loss_value = original_loss.item()
            if not math.isfinite(original_loss_value) or (
                    reviewed_loss_value is not None and not math.isfinite(reviewed_loss_value)):
                raise ValueError('Fine-tuning loss is not finite.')
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0, error_if_nonfinite=True)
            optimizer.step()
            if peak_working_set_bytes() > MEMORY_LIMIT:
                raise ValueError('CPU process exceeded the existing working-set budget.')
            original_ids.append(document_id)
            losses.append({'docile': original_loss_value, 'reviewed': reviewed_loss_value})
            suffix = f', reviewed loss {reviewed_loss_value:.4f}' if reviewed_loss_value is not None else ''
            print(f'Completed {step}/{steps} updates. DocILE loss {original_loss_value:.4f}{suffix}.', flush=True)
            if step == steps:
                break

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.output.parent) as work:
        staged = Path(work) / 'run'
        staged.mkdir()
        saved = staged / 'invoice-model.safetensors'
        save_model(model, saved)
        write_json(staged / 'training.json', {
            **metadata, 'checkpoint_sha256': sha256_file(saved), 'completed_steps': steps,
            'training_seconds': perf_counter() - started, 'mode': 'docile-control' if args.control else 'mixed',
            'learning_rate': LEARNING_RATE, 'review_weight': 0 if args.control else REVIEW_WEIGHT,
            'seed': SEED, 'docile_selection_seed': SEED + 20, 'field_types': FIELD_TYPES,
            'threads': args.threads, 'docile_fitting_ids': original_ids, 'reviewed_windows': reviewed_ids,
            'losses': losses,
        })
        staged.rename(args.output)
    print(f'Checkpoint saved to {args.output / saved.name}', flush=True)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--corpus', type=Path, required=True)
    parser.add_argument('--reviewed', type=Path, required=True)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--check', action='store_true', help='Validate input hashes and label windows without training.')
    parser.add_argument('--steps', type=int, help='Optimizer updates. Defaults to one pass over the reviewed windows.')
    parser.add_argument('--threads', type=int, default=4)
    parser.add_argument('--control', action='store_true', help='Run the same DocILE updates without review supervision.')
    args = parser.parse_args()
    if args.threads < 1 or (args.steps is not None and args.steps < 1):
        parser.error('Steps and threads must be positive.')
    if not args.check and (args.output is None or args.output.exists()):
        parser.error('Choose a new output directory for training.')

    import torch
    torch.set_num_threads(args.threads)
    candidate = json.loads(CANDIDATE.read_bytes())['methods']['layoutlmv3']
    checkpoint, reference = verified_checkpoint(private_run((ROOT / candidate['checkpoint']).parent))
    if reference['completed_steps'] != 600 or reference['checkpoint_sha256'] != candidate['checkpoint_sha256']:
        raise ValueError('Expected the pinned 600-update model as the starting checkpoint.')
    batch = args.reviewed.read_bytes()
    tokenizer, processor = processors()
    examples = list(reviewed_examples(json.loads(batch), args.corpus, tokenizer, processor))
    if not examples:
        raise ValueError('No reviewed training windows were found.')
    spans = sum(row[AMOUNT_COLUMN] == BEGIN for _, _, _, targets, _ in examples for row in targets)
    metadata = {'starting_checkpoint_sha256': reference['checkpoint_sha256'],
                'docile_archive_sha256': reference['archive_sha256'], 'reviewed_sha256': sha256(batch).hexdigest(),
                'reviewed_spans': spans, 'available_reviewed_windows': len(examples)}
    print(f'Inputs verified. 600-update checkpoint, {spans} reviewed spans across {len(examples)} windows.', flush=True)
    if not args.check:
        train(args, checkpoint, examples, tokenizer, processor, metadata)


if __name__ == '__main__':
    main()
