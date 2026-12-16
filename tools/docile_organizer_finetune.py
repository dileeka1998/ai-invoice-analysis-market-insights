"""Adapt the organizer checkpoint to description errors on DocILE fitting invoices."""
from argparse import ArgumentParser
from collections import defaultdict
from dataclasses import replace
from functools import partial
import json
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from research.data.audit_docile_splits import MANIFESTS, read_ids
from research.data.shared_ocr import PREPARATION
from research.model.layoutlmv3_inputs import MODEL_DIR
from research.model.train_invoice_model import ARCHIVE, SEED, ordered_ids, sha256_file
from tools.docile_organizer_reproduction import organizer_source, poppler_directory


DESCRIPTION = 'line_item_description'
LEARNING_RATE = 3e-5
LAST_BLOCK_LEARNING_RATE = 1e-5


def fitting_order():
    path = PREPARATION / 'manifests' / f"{MANIFESTS['fitting']}.json"
    ids = read_ids(path.read_bytes(), 'fitting')
    with ZipFile(ARCHIVE) as archive:
        train = read_ids(archive.read('train.json'), 'official train')
        validation = read_ids(archive.read('val.json'), 'official validation')
    if not ids <= train or ids & validation:
        raise ValueError('The fitting sample must be drawn exclusively from the official train split.')
    return ordered_ids(ids, SEED)


def description_targets(words, annotations):
    targets = []
    previous = None
    for word in words:
        overlaps = [word.bbox.intersection(field.bbox).area for field in annotations]
        index = max(range(len(overlaps)), key=overlaps.__getitem__)
        match = index if word.bbox.area > 0 and overlaps[index] >= .5 * word.bbox.area else None
        targets.append((match is not None and match != previous, match is not None and match == previous))
        previous = match
    return targets


def fitting_pages(dataset, processor, selected_pages=None):
    import numpy as np
    from PIL import Image
    from docile_inference_NER_multilabel_layoutLMv3 import get_sorted_field_candidates, normalize_bbox

    for document in dataset:
        with document:
            descriptions = [field for field in document.annotation.li_fields if field.fieldtype == DESCRIPTION]
            page_numbers = {field.page for field in descriptions}
            if selected_pages is not None:
                page_numbers &= selected_pages[document.docid]
            for page in sorted(page_numbers):
                ocr = [word for word in document.ocr.get_all_words(page, snapped=True) if word.text]
                if not ocr:
                    continue
                image = document.page_image(page)
                words, _ = get_sorted_field_candidates([
                    replace(word, bbox=word.bbox.to_absolute_coords(*image.size)) for word in ocr
                ])
                annotations = [replace(field, bbox=field.bbox.to_absolute_coords(*image.size))
                               for field in descriptions if field.page == page]
                targets = description_targets(words, annotations)
                if not any(begin or inside for begin, inside in targets):
                    continue
                pixels = np.array(image.resize((224, 224), Image.BICUBIC), dtype=np.uint8).transpose(2, 0, 1)
                encoding = processor(
                    pixels, [word.text for word in words],
                    boxes=[normalize_bbox(word.bbox.to_tuple(), image.size) for word in words],
                    truncation=True, padding=True, max_length=512, stride=0,
                    return_overflowing_tokens=True, return_tensors='pt',
                )
                encoding.pop('overflow_to_sample_mapping')
                yield document.docid, page, encoding, targets


def train(model, pages, steps, *, train_last_block=False, replay=None):
    import torch

    model.eval()
    model.requires_grad_(False)
    projection = model.classifier.out_proj
    projection.requires_grad_(True)
    selected = [model.config.label2id[f'{tag}-{DESCRIPTION}'] for tag in ('B', 'I')]
    frozen = [i for i in range(model.config.num_labels) if i not in selected]
    original = [value.detach().clone() for value in projection.parameters()]
    groups = [{'params': list(projection.parameters()), 'lr': LEARNING_RATE}]
    block = model.layoutlmv3.encoder.layer[-1]
    original_block = []
    if train_last_block:
        block.requires_grad_(True)
        original_block = [value.detach().clone() for value in block.parameters()]
        groups.append({'params': list(block.parameters()), 'lr': LAST_BLOCK_LEARNING_RATE})
    optimizer = torch.optim.AdamW(groups, weight_decay=0)
    history = []
    for docid, page, encoding, word_targets in pages:
        if replay is not None and (docid, page) != replay[len(history)]:
            raise ValueError('Fitting pages differ from the description-only update order.')
        word_ids = [encoding.word_ids(i) for i in range(encoding['input_ids'].shape[0])]
        mask = torch.tensor([[index is not None for index in window] for window in word_ids])
        targets = torch.tensor([word_targets[index] for window in word_ids for index in window
                                if index is not None], dtype=torch.float32)
        encoding['pixel_values'] = torch.stack(list(encoding['pixel_values']))
        optimizer.zero_grad(set_to_none=True)
        logits = model(**encoding).logits[mask][:, selected]
        mistakes = int((logits.detach().gt(0) != targets.bool()).sum().item())
        if mistakes == 0 and replay is None:
            continue
        loss = torch.nn.functional.binary_cross_entropy_with_logits(logits, targets)
        if not torch.isfinite(loss):
            raise ValueError('Non-finite description loss.')
        loss.backward()
        optimizer.step()
        history.append({'document_id': docid, 'page': page, 'loss': loss.item(), 'tag_errors': mistakes})
        print(f'Description update {len(history)}/{steps}: loss {loss.item():.4f}, {mistakes} tag errors',
              flush=True)
        if len(history) == steps:
            break
    if len(history) != steps:
        raise ValueError('Too few eligible fitting pages for the requested updates.')
    for before, after in zip(original, projection.parameters(), strict=True):
        if not torch.equal(before[frozen], after[frozen]):
            raise ValueError('An output row outside the description labels changed.')
    if all(torch.equal(before[selected], after[selected])
           for before, after in zip(original, projection.parameters(), strict=True)):
        raise ValueError('Description output rows did not change.')
    if train_last_block and all(torch.equal(before, after)
                                for before, after in zip(original_block, block.parameters(), strict=True)):
        raise ValueError('The last encoder block did not change.')
    return history


def replay_plan(path, source_hash, revision, fitting_ids, steps):
    control = json.loads(path.read_bytes())
    if (control['baseline_sha256'] != source_hash or control['upstream_revision'] != revision
            or control.get('last_block_learning_rate') is not None or control['learning_rate'] != LEARNING_RATE):
        raise ValueError('Replay requires a description-only control derived from the same baseline.')
    if steps > len(control['updates']):
        raise ValueError('The replay report does not contain that many updates.')
    replay = [(item['document_id'], item['page']) for item in control['updates'][:steps]]
    selected_pages = defaultdict(set)
    for docid, page in replay:
        if page < 0 or page in selected_pages[docid]:
            raise ValueError('Replay requires distinct fitting pages.')
        selected_pages[docid].add(page)
    if not selected_pages.keys() <= set(fitting_ids):
        raise ValueError('A replay invoice is outside the verified fitting split.')
    return replay, selected_pages


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--upstream', type=Path, required=True)
    parser.add_argument('--baseline-run', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--steps', type=int, default=1)
    parser.add_argument('--poppler-dir', type=Path)
    parser.add_argument('--train-last-block', action='store_true', help='Also update the final encoder block.')
    parser.add_argument('--replay-updates', type=Path, help='Replay training.json from the description-only control.')
    args = parser.parse_args()
    if args.steps < 1 or args.output.exists():
        parser.error('Choose a positive update count and a new output directory.')
    upstream = args.upstream.resolve()
    _, revision = organizer_source(upstream)
    poppler = poppler_directory(args.poppler_dir, upstream)

    from docile.dataset import CachingConfig, Dataset, document_images
    from my_layoutlmv3 import MyLayoutLMv3ForTokenClassification
    from transformers import AutoConfig, LayoutLMv3Processor
    import torch

    from tools.docile_organizer_reproduction import CHECKPOINT

    baseline = json.loads((args.baseline_run / 'comparison.json').read_bytes())
    checkpoint = args.baseline_run / CHECKPOINT
    source_hash = sha256_file(checkpoint / 'pytorch_model.bin')
    if (baseline['documents'] != 500 or baseline['checkpoint_sha256'] != source_hash
            or baseline['upstream_revision'] != revision):
        raise ValueError('Use the verified full organizer reproduction and its original source checkout.')
    fitting_ids = fitting_order()
    replay, selected_pages = None, None
    replay_hash = None
    if args.replay_updates is not None:
        replay, selected_pages = replay_plan(args.replay_updates, source_hash, revision, fitting_ids, args.steps)
        fitting_ids = list(selected_pages)
        replay_hash = sha256_file(args.replay_updates)
    torch.manual_seed(SEED)
    torch.set_num_threads(4)
    model, status = MyLayoutLMv3ForTokenClassification.from_pretrained(
        checkpoint, config=AutoConfig.from_pretrained(checkpoint, local_files_only=True),
        local_files_only=True, output_loading_info=True
    )
    if any(status.get(key) for key in ('missing_keys', 'unexpected_keys', 'mismatched_keys', 'error_msgs')):
        raise ValueError(f'The original prediction head was not restored exactly: {status}')
    processor = LayoutLMv3Processor.from_pretrained(MODEL_DIR, apply_ocr=False, local_files_only=True)
    dataset = Dataset('organizer-fitting', ARCHIVE, docids=fitting_ids, load_annotations=False,
                      load_ocr=False, cache_images=CachingConfig.OFF)
    with patch.object(document_images, 'convert_from_bytes',
                      partial(document_images.convert_from_bytes, poppler_path=poppler)):
        pages = fitting_pages(dataset, processor, selected_pages)
        try:
            history = train(model, pages, args.steps, train_last_block=args.train_last_block, replay=replay)
        finally:
            pages.close()
    destination = args.output / 'checkpoint'
    args.output.mkdir(parents=True)
    model.save_pretrained(destination, safe_serialization=True)
    report = {
        'training_scope': 'official train, project fitting invoices',
        'baseline_sha256': source_hash,
        'checkpoint_sha256': sha256_file(destination / 'model.safetensors'),
        'upstream_revision': revision,
        'trained_labels': [f'{tag}-{DESCRIPTION}' for tag in ('B', 'I')],
        'learning_rate': LEARNING_RATE,
        'last_block_learning_rate': LAST_BLOCK_LEARNING_RATE if args.train_last_block else None,
        'replay_updates_sha256': replay_hash,
        'updates': history,
    }
    (args.output / 'training.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(f'Adapted checkpoint: {destination}')


if __name__ == '__main__':
    main()
