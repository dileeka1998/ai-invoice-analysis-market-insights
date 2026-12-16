"""Local adapter for the organizer's synthetic RoBERTa-base LIR checkpoint."""
from functools import partial
import getpass
from hashlib import sha256
from pathlib import Path, PurePosixPath
import re
import shutil
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

from research.data.prepare_docile_pilot import write_json
from research.model.train_invoice_model import sha256_file
from tools.docile_roberta_comparison import read
from tools.download_docile_roberta_predictions import FOLDER, MEMBER, NAME, PREDICTIONS, RemoteZip, SafeError

MODEL = FOLDER / 'docile-roberta-base-synthetic'
WEIGHTS = {'pytorch_model.bin', 'model.safetensors'}
ALLOWED = WEIGHTS | {'config.json', 'tokenizer.json', 'tokenizer_config.json', 'special_tokens_map.json',
                     'added_tokens.json', 'vocab.json', 'merges.txt'}
BUDGET = 1024 ** 3


def extract(release, dest, expected):
    refs = [entry for entry in release.infolist() if entry.filename == MEMBER]
    if (len(refs) != 1 or refs[0].file_size > 32 * 1024**2
            or sha256(release.read(refs[0])).hexdigest() != expected):
        raise SafeError('The archive does not match the validation predictions used in development.')
    entries = {}
    for info in release.infolist():
        path = PurePosixPath(info.filename)
        if (len(path.parts) != 3 or path.parts[0] != 'checkpoints' or path.name not in ALLOWED
                or not re.fullmatch(r'roberta_base_with_synthetic_pretraining(?:_\d+)?', path.parts[1])):
            continue
        if path.name in entries:
            raise SafeError('Multiple checkpoint files share the same name.')
        entries[path.name] = info
    if (len({PurePosixPath(i.filename).parent for i in entries.values()}) != 1
            or len(entries.keys() & WEIGHTS) != 1 or 'config.json' not in entries
            or not ('tokenizer.json' in entries or {'vocab.json', 'merges.txt'} <= entries.keys())
            or sum(i.file_size for i in entries.values()) > BUDGET):
        raise SafeError('Expected one complete RoBERTa-base synthetic checkpoint with its tokenizer.')
    if shutil.disk_usage(dest).free < sum(i.file_size for i in entries.values()) + 64 * 1024**2:
        raise SafeError('Insufficient free space for the RoBERTa checkpoint.')
    for name, info in sorted(entries.items(), key=lambda p: p[1].file_size):
        print(f'Reading {name} ({info.file_size:,} bytes).', flush=True)
        with release.open(info) as src, (dest / name).open('xb') as out:
            shutil.copyfileobj(src, out, length=8 * 1024**2)
    return {'release': NAME, 'directory': PurePosixPath(entries['config.json'].filename).parent.name,
            'validation_sha256': expected, 'files': {name: sha256_file(dest / name) for name in entries}}


def checkpoint():
    expected = sha256_file(PREDICTIONS)
    if not MODEL.exists():
        source = FOLDER / NAME
        if not source.is_file():
            if not sys.stdin.isatty():
                raise SafeError('Use an interactive terminal for the hidden DocILE token prompt.')
            token = getpass.getpass('DocILE token (hidden, used only for this download): ').strip()
            if not token or any(c.isspace() for c in token):
                raise SafeError('Expected a nonempty DocILE token without whitespace.')
            try:
                source = RemoteZip(token, max_bytes=BUDGET)
            except (Exception, KeyboardInterrupt):
                raise SafeError('Cannot open the official checkpoint archive. Check access and network.') from None
        with TemporaryDirectory(dir=FOLDER) as tmp:
            stage = Path(tmp) / 'checkpoint'
            stage.mkdir()
            try:
                with ZipFile(source) as archive:
                    manifest = extract(archive, stage, expected)
            except SafeError:
                raise
            except (Exception, KeyboardInterrupt):
                # Network exceptions may include a credential-bearing URL.
                raise SafeError('Checkpoint transfer failed. Check network access or use the local ZIP.') from None
            write_json(stage / 'manifest.json', manifest)
            stage.rename(MODEL)
    manifest = read(MODEL / 'manifest.json')
    files = {p.name: sha256_file(p) for p in MODEL.iterdir() if p.name != 'manifest.json'}
    if (manifest['validation_sha256'] != expected or not files.keys() <= ALLOWED
            or files != manifest['files'] or len(files.keys() & WEIGHTS) != 1):
        raise SafeError('Checkpoint contents differ from the recorded release.')
    return manifest


def inference_code(source):
    # The test ZIP lacks gold labels. Run through the original LIR serialization only.
    marker = '    # Call DocILE evaluation\n'
    sort = '            sorted_fields, clusters = get_sorted_field_candidates(ocr)\n'
    if source.count(marker) != 1 or source.count(sort) != 1 or sort not in source.split(marker)[0]:
        raise ValueError('Unsupported organizer inference revision.')
    return source.split(marker)[0].replace(sort, '            if not ocr:\n                continue\n' + sort)


def infer(source, dataset, archive, split, poppler, checkpoint_dir=MODEL):
    import docile.dataset
    from docile.dataset import document_images
    import torch
    from transformers import AutoTokenizer

    code = inference_code(source.read_text(encoding='utf-8'))
    tokenizer = AutoTokenizer.from_pretrained(checkpoint_dir, local_files_only=True, add_prefix_space=True)
    if not tokenizer.is_fast:
        raise ValueError('A fast RoBERTa tokenizer is required for word alignment.')
    with TemporaryDirectory(dir=source.parents[3]) as tmp:
        args = [str(source), '--split', split, '--docile_path', str(archive), '--checkpoint',
                str(checkpoint_dir), '--output_dir', tmp, '--merge_strategy', 'new']
        with (patch.object(sys, 'argv', args), patch.object(docile.dataset, 'Dataset', return_value=dataset),
              patch.object(AutoTokenizer, 'from_pretrained', return_value=tokenizer),
              patch.object(document_images, 'convert_from_bytes',
                           partial(document_images.convert_from_bytes, poppler_path=poppler)),
              torch.inference_mode()):
            exec(compile(code, str(source), 'exec'), {'__name__': '__main__', '__file__': str(source)})
        records = read(Path(tmp) / f'{split}_predictions_LIR.json')
    if records.keys() != set(dataset.docids):
        raise ValueError('Organizer inference returned the wrong document IDs.')
    return records
