"""Plan and train matched full-label adaptations of the final DocILE organizer model."""
from argparse import ArgumentParser
import ast
import base64
from bisect import bisect_left, bisect_right
import dataclasses
from functools import partial
from io import BytesIO
import json
from pathlib import Path
from unittest.mock import patch

from research.data.prepare_docile_pilot import write_json
from research.model.layoutlmv3_inputs import MODEL_DIR
from research.model.train_invoice_model import ARCHIVE, SEED, sha256_file
from tools.docile_organizer_finetune import DESCRIPTION, fitting_order
from tools.docile_organizer_reproduction import CHECKPOINT, organizer_source, poppler_directory


LEARNING_RATE = 1e-5
WEIGHT_DECAY = .001
LABEL_COUNT = 116
TARGET_HELPERS = {
    'normalize_bbox', 'tag_fields_with_entities', 'get_center_line_clusters',
    'split_fields_by_text_lines', 'get_sorted_field_candidates', 'get_data_from_docile',
}


def organizer_targets(source):
    """Load the upstream data helpers without importing its Arrow-based trainer."""
    import numpy as np
    from docile.dataset import KILE_FIELDTYPES, LIR_FIELDTYPES
    from helpers import FieldWithGroups
    from PIL import Image
    from tqdm import tqdm

    trainer = source.with_name('docile_train_NER_multilabel_layoutLMv3.py')
    module = ast.parse(trainer.read_text(encoding='utf-8'), filename=str(trainer))
    helpers = [node for node in module.body if isinstance(node, ast.FunctionDef) and node.name in TARGET_HELPERS]
    if {node.name for node in helpers} != TARGET_HELPERS:
        raise ValueError('The upstream trainer no longer exposes the expected data helpers.')
    scope = {'base64': base64, 'bisect_left': bisect_left, 'bisect_right': bisect_right,
             'BytesIO': BytesIO, 'dataclasses': dataclasses, 'FieldWithGroups': FieldWithGroups,
             'Image': Image, 'np': np, 'tqdm': partial(tqdm, disable=True)}
    # Supplying the original label map makes the fallback classes list unnecessary.
    scope['classes'] = ['KILE_background', 'LI_background', 'LIR_background', *KILE_FIELDTYPES, *LIR_FIELDTYPES]
    exec(compile(ast.Module(body=helpers, type_ignores=[]), str(trainer), 'exec'), scope)
    return scope


def encoded_pages(document, processor, label_ids, helpers):
    import numpy as np
    from PIL import Image
    import torch

    labels = list(label_ids)
    with document:
        fields_by_page, metadata = helpers['get_data_from_docile']([document])
    for fields, meta in zip(fields_by_page, metadata, strict=True):
        tagged = helpers['tag_fields_with_entities'](fields, labels)
        if not tagged:
            continue
        words, tags, boxes = zip(*tagged, strict=True)
        if not any(DESCRIPTION in tag for word_tags in tags for tag in word_tags):
            continue
        with Image.open(BytesIO(base64.b64decode(meta['img_b64']))) as image:
            pixels = np.array(image, dtype=np.uint8)
        image_size = (meta['img_w'], meta['img_h'])
        encoding = processor(
            pixels.transpose(2, 0, 1), list(words),
            boxes=[helpers['normalize_bbox'](box[0], image_size) for box in boxes],
            truncation=True, padding=True, max_length=512, stride=0,
            return_overflowing_tokens=True, return_tensors='pt',
        )
        encoding.pop('overflow_to_sample_mapping')
        encoding['pixel_values'] = torch.stack(list(encoding['pixel_values']))
        target = torch.zeros((*encoding['input_ids'].shape, len(labels)), dtype=torch.bool)
        for window in range(target.shape[0]):
            for token, word in enumerate(encoding.word_ids(window)):
                if word is not None:
                    target[window, token, [label_ids[tag] for tag in tags[word]]] = True
        name_ids = [label_ids[f'{tag}-{DESCRIPTION}'] for tag in ('B', 'I')]
        if not target[:, :, name_ids].any():
            continue
        yield meta['page_n'], encoding, target


def hardness(logits, target, label_ids):
    description_ids = [label_ids[f'{tag}-{DESCRIPTION}'] for tag in ('B', 'I')]
    row_ids = [label_ids[tag] for tag in ('B-LI', 'E-LI')]
    expected_description = target[:, :, description_ids].any(dim=-1)
    predicted_description = logits[:, :, description_ids].gt(0).any(dim=-1)
    missing = (expected_description & ~predicted_description).sum().item()
    boundary_errors = (expected_description.unsqueeze(-1)
                       & (logits[:, :, row_ids].gt(0) != target[:, :, row_ids])).any(dim=-1).sum().item()
    denominator = expected_description.sum().item()
    return {'description_tokens': denominator, 'missing_description_tokens': missing,
            'row_boundary_errors_in_descriptions': boundary_errors,
            'hardness': (missing + boundary_errors) / denominator}


def choose_arms(pool, steps):
    shared = steps // 2
    additional = steps - shared
    # Targeted replacements come from fitting invoices outside the standard arm.
    hard_indices = sorted(sorted(range(steps, len(pool)),
                                 key=lambda index: -pool[index]['hardness'])[:additional])
    return {'standard': list(range(steps)), 'targeted': list(range(shared)) + hard_indices}


def plan(model, dataset, processor, helpers, steps, pool_pages, device):
    import torch

    model.eval()
    pool = []
    with torch.inference_mode():
        for document in dataset:
            first = next(encoded_pages(document, processor, model.config.label2id, helpers), None)
            if first is None:
                continue
            page, encoding, target = first
            logits = model(**encoding.to(device)).logits.cpu()
            row = {'document_id': document.docid, 'page': page, **hardness(logits, target, model.config.label2id)}
            pool.append(row)
            if len(pool) % 25 == 0 or len(pool) == pool_pages:
                print(f'Planned {len(pool)}/{pool_pages} fitting pages.', flush=True)
            if len(pool) == pool_pages:
                break
    if len(pool) != pool_pages:
        raise ValueError('The fitting split does not contain enough eligible pages for this plan.')
    return pool, choose_arms(pool, steps)


def train(model, dataset, processor, helpers, selected, device):
    import torch

    model.requires_grad_(False)
    model.layoutlmv3.encoder.layer[-1].requires_grad_(True)
    model.classifier.requires_grad_(True)
    model.train()
    trainable = [p for p in model.parameters() if p.requires_grad]
    update_check = [model.classifier.out_proj.weight, model.layoutlmv3.encoder.layer[-1].output.dense.weight]
    before = [p.detach().clone() for p in update_check]
    optimizer = torch.optim.AdamW(trainable, lr=LEARNING_RATE, weight_decay=WEIGHT_DECAY)
    history = []
    for step, row in enumerate(selected, 1):
        docid = row['document_id']
        first = next(encoded_pages(dataset[docid], processor, model.config.label2id, helpers), None)
        if first is None or first[0] != row['page']:
            raise ValueError(f'Fitting input changed for {docid}.')
        page, encoding, target = first
        optimizer.zero_grad(set_to_none=True)
        loss = model(**encoding.to(device), labels=target.to(device)).loss
        if not torch.isfinite(loss):
            raise ValueError('Non-finite full-label loss.')
        loss.backward()
        torch.nn.utils.clip_grad_norm_(trainable, max_norm=1.0, error_if_nonfinite=True)
        optimizer.step()
        history.append({'document_id': docid, 'page': page, 'loss': loss.item()})
        if step == 1 or step % 10 == 0 or step == len(selected):
            print(f'Full-label update {step}/{len(selected)}: loss {loss.item():.5f}', flush=True)
    if any(torch.equal(initial, current) for initial, current in zip(before, update_check, strict=True)):
        raise ValueError('The full label head and final encoder block must both receive updates.')
    return history


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--upstream', type=Path, required=True)
    parser.add_argument('--baseline-run', type=Path, required=True)
    parser.add_argument('--poppler-dir', type=Path)
    command = parser.add_subparsers(dest='command', required=True)
    planning = command.add_parser('plan')
    planning.add_argument('--steps', type=int, default=300)
    planning.add_argument('--pool-pages', type=int, default=600)
    planning.add_argument('--output', type=Path, required=True)
    training = command.add_parser('train')
    training.add_argument('--plan', type=Path, required=True)
    training.add_argument('--arm', choices=('standard', 'targeted'), required=True)
    training.add_argument('--output', type=Path, required=True)
    training.add_argument('--smoke', action='store_true', help='Train one fitting page to verify this plan.')
    args = parser.parse_args()
    if args.output.exists():
        parser.error('Choose a new output path.')
    if args.command == 'plan' and (args.steps < 1 or args.pool_pages < args.steps * 2 - args.steps // 2):
        parser.error('The fitting pool must cover the standard arm and the targeted replacement pages.')
    upstream = args.upstream.resolve()
    source, revision = organizer_source(upstream)
    poppler = poppler_directory(args.poppler_dir, upstream)

    from docile.dataset import CachingConfig, Dataset, document_images
    from my_layoutlmv3 import MyLayoutLMv3ForTokenClassification
    from transformers import AutoConfig, LayoutLMv3Processor
    import torch

    original = json.loads((args.baseline_run / 'comparison.json').read_bytes())
    checkpoint = args.baseline_run / CHECKPOINT
    source_hash = sha256_file(checkpoint / 'pytorch_model.bin')
    if original['checkpoint_sha256'] != source_hash or original['upstream_revision'] != revision:
        raise ValueError('Use the verified organizer checkpoint and its original upstream checkout.')
    torch.manual_seed(SEED)
    torch.set_num_threads(4)
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    config = AutoConfig.from_pretrained(checkpoint, local_files_only=True)
    model, status = MyLayoutLMv3ForTokenClassification.from_pretrained(
        checkpoint, config=config, local_files_only=True, output_loading_info=True
    )
    if config.num_labels != LABEL_COUNT or any(status.get(key) for key in
                                               ('missing_keys', 'unexpected_keys', 'mismatched_keys', 'error_msgs')):
        raise ValueError('The organizer’s complete prediction head could not be restored.')
    model.to(device)
    processor = LayoutLMv3Processor.from_pretrained(MODEL_DIR, apply_ocr=False, local_files_only=True)
    helpers = organizer_targets(source)
    ids = fitting_order()
    identity = {'baseline_sha256': source_hash, 'upstream_revision': revision, 'label_count': LABEL_COUNT,
                'scope': 'official DocILE train, project fitting invoices'}
    with patch.object(document_images, 'convert_from_bytes',
                      partial(document_images.convert_from_bytes, poppler_path=poppler)):
        if args.command == 'plan':
            dataset = Dataset('full-label-plan', ARCHIVE, docids=ids, load_annotations=False,
                              load_ocr=False, cache_images=CachingConfig.OFF)
            pool, arms = plan(model, dataset, processor, helpers, args.steps, args.pool_pages, device)
            write_json(args.output, {**identity, 'pool': pool, 'arms': arms, 'steps': args.steps})
            for arm, indices in arms.items():
                mean_hardness = sum(pool[index]['hardness'] for index in indices) / len(indices)
                print(f'{arm}: {len(indices)} pages, mean description and row error score {mean_hardness:.4f}')
            print(f'Fitting-page plan: {args.output}')
            return
        recorded = json.loads(args.plan.read_bytes())
        if any(recorded.get(key) != value for key, value in identity.items()):
            raise ValueError('The training plan refers to a different baseline or upstream source.')
        from tools.docile_audited_replacement_plan import SELECTION, replacement_arms

        audited_replacements = recorded.get('selection_rule') == SELECTION
        expected = (replacement_arms(recorded) if audited_replacements
                    else choose_arms(recorded['pool'], recorded['steps']))
        if recorded['arms'] != expected:
            raise ValueError('The fitting-page assignments differ from the matched sampling rule.')
        selected = [recorded['pool'][index] for index in recorded['arms'][args.arm]]
        selected_ids = [row['document_id'] for row in selected]
        if (len(selected_ids) != recorded['steps'] or len(set(selected_ids)) != len(selected_ids)
                or not set(selected_ids) <= set(ids)):
            raise ValueError('The selected arm must contain the planned number of distinct fitting invoices.')
        if args.smoke:
            step = recorded['replacements'][0]['standard_index'] if audited_replacements else 0
            selected, selected_ids = [selected[step]], [selected_ids[step]]
        dataset = Dataset('full-label-train', ARCHIVE, docids=selected_ids, load_annotations=False,
                          load_ocr=False, cache_images=CachingConfig.OFF)
        history = train(model, dataset, processor, helpers, selected, device)
    args.output.mkdir(parents=True)
    destination = args.output / 'checkpoint'
    model.save_pretrained(destination, safe_serialization=True)
    write_json(args.output / 'training.json',
               {**identity, 'arm': args.arm, 'plan_sha256': sha256_file(args.plan), 'device': device,
                'smoke': args.smoke,
                'learning_rate': LEARNING_RATE, 'weight_decay': WEIGHT_DECAY,
                'checkpoint_sha256': sha256_file(destination / 'model.safetensors'), 'updates': history})
    print(f'Adapted checkpoint: {destination}')


if __name__ == '__main__':
    main()
