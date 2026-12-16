"""Check, fine-tune, and compare the two organizer-provided DocILE initializations."""
from argparse import ArgumentParser
import json
from math import isfinite
from pathlib import Path, PurePosixPath
from shutil import copyfileobj
from tempfile import TemporaryDirectory
from time import perf_counter
from uuid import uuid4
from zipfile import ZipFile

from research.model.layoutlmv3_inputs import MODEL_DIR
from research.model.layoutlmv3_targets import FIELD_TYPES, token_targets, word_targets
from research.model.train_invoice_model import (
    ARCHIVE, CONFIGURATION, LEARNING_RATE, MEMORY_LIMIT, PREPARATION, ROOT, RUN_ROOT, SEED, TAG_WEIGHTS,
    development_ids, eligible_pages, page_inputs, peak_working_set_bytes, private_run, processors, sha256_file,
    verified_checkpoint, verify_archive, write_json,
)

from .download_docile_pretraining import ARCHIVES, DESTINATION


PREFIXES = ('model.layoutlmv3.', 'layoutlmv3.', 'model.', 'backbone.', '')


def checkpoint_member(archive, arm):
    names = [PurePosixPath(entry.filename) for entry in archive.infolist() if not entry.is_dir()]
    if arm == 'unsupervised':
        matches = [name for name in names if name.name == 'layoutlmv3_pretraining.ckpt']
    else:
        matches = [name for name in names if any(
            part.endswith('synthetic_pretraining_187500') for part in name.parts[:-1]
        ) and name.name in {'model.safetensors', 'pytorch_model.bin'}]
        safe = [name for name in matches if name.suffix == '.safetensors']
        matches = safe or matches
    if len(matches) != 1:
        raise ValueError(f'Expected one documented {arm} checkpoint file in the archive. '
                         'Inspect the official archive layout and pass --weights with the exact source file.')
    return matches[0].as_posix()


def read_weights(path):
    import torch
    from safetensors.torch import load_file

    if path.suffix == '.safetensors':
        return load_file(path, device='cpu')
    payload = torch.load(path, map_location='cpu', weights_only=True)
    return payload.get('state_dict', payload)


def select_backbone(weights, expected):
    selected = {}
    failures = []
    for name, tensor in expected.items():
        matches = [key for prefix in PREFIXES if (key := prefix + name) in weights]
        if len(matches) != 1 or not hasattr(weights[matches[0]], 'shape') or weights[matches[0]].shape != tensor.shape:
            failures.append(name)
        else:
            selected[name] = weights[matches[0]]
    if failures:
        raise ValueError(f'Backbone coverage failed for {len(failures)} tensors. First names: {", ".join(failures[:5])}')
    return selected


def initialize(arm, weights_path=None):
    import torch
    from transformers import LayoutLMv3Config, LayoutLMv3Model
    from research.model.layoutlmv3_invoice import InvoiceLayoutLMv3

    torch.manual_seed(SEED)
    config = LayoutLMv3Config.from_pretrained(MODEL_DIR, local_files_only=True)
    model = InvoiceLayoutLMv3(LayoutLMv3Model(config))
    with TemporaryDirectory() as temporary:
        if weights_path is None:
            source = DESTINATION / ARCHIVES[arm]
            with ZipFile(source) as archive:
                member = checkpoint_member(archive, arm)
                weights_path = Path(temporary) / PurePosixPath(member).name
                with archive.open(member) as stream, weights_path.open('xb') as output:
                    copyfileobj(stream, output, length=4 * 1024**2)
        else:
            source = weights_path
            member = None
        fingerprint = sha256_file(weights_path)
        expected = model.backbone.state_dict()
        selected = select_backbone(read_weights(weights_path), expected)
        model.backbone.load_state_dict(selected, strict=True)
    return model, {'arm': arm, 'source_filename': source.name, 'archive_member': member,
                   'base_weights_sha256': fingerprint, 'loaded_backbone_tensors': len(expected)}


def train(args, model, initialization):
    import torch
    from importlib.metadata import version
    from safetensors.torch import save_model
    from research.model.layoutlmv3_invoice import field_loss

    archive_hash = verify_archive()
    tokenizer, processor = processors()
    model.train()
    optimizer = torch.optim.AdamW(model.parameters(), lr=LEARNING_RATE, foreach=False)
    weights = torch.tensor(TAG_WEIGHTS)
    used, losses = [], []
    started = perf_counter()
    with ZipFile(ARCHIVE) as archive:
        fitting, _ = development_ids(PREPARATION, archive)
        for docid, ocr, encoding in eligible_pages(archive, fitting, tokenizer, SEED):
            annotation = json.loads(archive.read(f'annotations/{docid}.json'))
            if annotation['metadata']['page_count'] != 1:
                raise ValueError('Annotation and OCR page counts differ.')
            fields = annotation['field_extractions'] + annotation['line_item_extractions']
            tags = word_targets(ocr.pages[0], fields, page_index=0)
            targets = torch.tensor([token_targets(tags.tags, encoding.word_ids())], dtype=torch.long)
            _, inputs = page_inputs(archive, docid, ocr, encoding, processor)
            optimizer.zero_grad(set_to_none=True)
            loss = field_loss(model(**inputs), targets, weights)
            if not isfinite(loss.item()):
                raise ValueError('Nonfinite training loss.')
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0, error_if_nonfinite=True)
            optimizer.step()
            if peak_working_set_bytes() > MEMORY_LIMIT:
                raise ValueError('CPU process exceeded the existing working-set budget.')
            used.append(docid)
            losses.append(loss.item())
            if len(used) % 8 == 0 or len(used) == args.steps:
                print(f'Completed {len(used)}/{args.steps} fitting updates.', flush=True)
            if len(used) == args.steps:
                break
    if len(used) != args.steps:
        raise ValueError('Fitting exhausted before the requested update count.')

    RUN_ROOT.mkdir(parents=True, exist_ok=True)
    run_dir = RUN_ROOT / f'docile-{args.arm}-{uuid4().hex}'
    with TemporaryDirectory(dir=RUN_ROOT) as temporary:
        pending = Path(temporary) / 'run'
        pending.mkdir()
        checkpoint = pending / 'invoice-model.safetensors'
        save_model(model, checkpoint)
        write_json(pending / 'training.json', {
            'configuration_id': CONFIGURATION, 'initialization': initialization,
            'base_weights_sha256': initialization['base_weights_sha256'], 'archive_sha256': archive_hash,
            'checkpoint_sha256': sha256_file(checkpoint), 'completed_steps': len(used), 'seed': SEED,
            'threads': args.threads, 'device': 'CPU', 'batch_size': 1, 'optimizer': 'AdamW',
            'learning_rate': LEARNING_RATE, 'tag_weights': TAG_WEIGHTS, 'gradient_clip_norm': 1.0,
            'field_types': FIELD_TYPES, 'training_seconds': perf_counter() - started,
            'packages': {name: version(name) for name in ('torch', 'transformers', 'safetensors', 'PyMuPDF', 'Pillow')},
        })
        write_json(pending / 'fitting_ids.json', used)
        write_json(pending / 'losses.json', losses)
        pending.rename(run_dir)
    print(f'Private run artifacts: {run_dir.relative_to(ROOT)}')


def compare(args):
    reports = [json.loads(path.read_bytes()) for path in (args.unsupervised, args.synthetic)]
    recipes = [dict(report['training_recipe']) for report in reports]
    sources = [recipe.pop('base_weights_sha256') for recipe in recipes]
    left, right = reports
    if (sources[0] == sources[1] or recipes[0] != recipes[1] or any(
            left[key] != right[key] for key in ('workload', 'updates', 'fitting_ids_sha256', 'scorer_version')
    )):
        raise ValueError('Expected different initializations with matching training and tuning workloads.')
    scores = [report['tasks']['LIR']['metrics']['f1'] for report in reports]
    print(f'Unsupervised: {scores[0]:.2%}')
    print(f'Unsupervised + synthetic: {scores[1]:.2%}')
    print(f'Synthetic-stage difference: {(scores[1] - scores[0]) * 100:+.2f} percentage points.')


def export(args):
    from research.data.invoice_labels import LINE_ITEM_LABELS
    from research.model.layoutlmv3_windows import DEFAULT_OVERLAP
    from tools.docile_blind_export import TEST_ARCHIVE, export_method, test_ids

    run_dir = private_run(args.run_dir)
    checkpoint, training = verified_checkpoint(run_dir)
    if training['completed_steps'] not in (300, 600, 1200) or 'initialization' not in training:
        raise ValueError('Choose a completed pretraining study checkpoint after development scoring.')
    if args.output.exists():
        raise ValueError('Choose a fresh export directory.')
    source_hash = sha256_file(TEST_ARCHIVE)
    settings = {'checkpoint': checkpoint.relative_to(ROOT).as_posix(), 'checkpoint_sha256': training['checkpoint_sha256'],
                'revision': 'docile-pretraining-follow-up-v1', 'cutoffs': {'KILE': .8, 'LIR': 0.0},
                'overlap': DEFAULT_OVERLAP}
    with ZipFile(TEST_ARCHIVE) as archive, ZipFile(ARCHIVE) as original:
        ids = test_ids(archive, original)
        predictions, status = export_method(archive, ids, f'docile-pretraining-{uuid4().hex}', 'layoutlmv3', settings, 4)
    if status['statuses'] != {'completed': len(ids)}:
        raise ValueError('Some official test invoices did not complete. Review the extraction errors.')
    args.output.mkdir(parents=True)
    path = args.output / 'layoutlmv3-lir.json'
    write_json(path, predictions)
    write_json(args.output / 'summary.json', {
        'scope': 'official-test-follow-up', 'documents': len(ids), 'archive_sha256': source_hash,
        'initialization': training['initialization'], 'settings': settings, 'scored_field_scope': LINE_ITEM_LABELS,
        'status': status, 'predictions_sha256': sha256_file(path),
    })
    print(f'Private prediction file: {path}')


def main():
    parser = ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    for command in ('check', 'train'):
        task = commands.add_parser(command)
        task.add_argument('--arm', choices=tuple(ARCHIVES), required=True)
        task.add_argument('--weights', type=Path, help='Explicit official checkpoint file if the archive layout differs.')
        task.add_argument('--threads', type=int, default=4)
        if command == 'train':
            task.add_argument('--steps', choices=(1, 300, 600, 1200), type=int, default=300)
    comparison = commands.add_parser('compare')
    comparison.add_argument('--unsupervised', type=Path, required=True)
    comparison.add_argument('--synthetic', type=Path, required=True)
    submission = commands.add_parser('export', help='Prepare a local official-test prediction JSON.')
    submission.add_argument('--run-dir', type=Path, required=True)
    submission.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.command == 'compare':
        compare(args)
        return
    if args.command == 'export':
        export(args)
        return

    import torch
    if args.threads < 1:
        parser.error('Threads must be positive.')
    torch.set_num_threads(args.threads)
    model, initialization = initialize(args.arm, args.weights)
    print(json.dumps(initialization, indent=2), flush=True)
    if args.command == 'train':
        train(args, model, initialization)


if __name__ == '__main__':
    main()
