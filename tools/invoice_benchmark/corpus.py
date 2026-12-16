"""Read a pinned public case plan and optional fixture answers stored locally."""
import hashlib
import json
from pathlib import Path
import re
from urllib.request import urlopen

PLAN = Path(__file__).with_name('cases.json')
MEDIA_TYPES = {'.pdf': 'application/pdf', '.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg'}


def read_json(path: Path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def checked_path(root: Path, filename: str) -> Path:
    if not re.fullmatch(r'[a-zA-Z0-9._-]+', filename) or filename in {'.', '..'}:
        raise ValueError('Expected a fixture filename without a path.')
    return root / filename


def verified_bytes(path: Path, expected: str) -> bytes:
    content = path.read_bytes()
    if hashlib.sha256(content).hexdigest() != expected.lower():
        raise ValueError(f'Fixture hash differs for {path.name}.')
    return content


def _cases_by_split(plan: dict, manifest: dict) -> dict[str, list[dict]]:
    by_id = {case['doc_id']: case for case in manifest['documents']}
    assigned = {}
    splits = {}
    for split in ('regression', 'holdout'):
        ids = plan[split]
        if len(ids) != len(set(ids)):
            raise ValueError(f'Duplicate fixture in {split}.')
        splits[split] = []
        for case_id in ids:
            case = by_id[case_id]
            family = case.get('base_id') or case_id
            if family in assigned and assigned[family] != split:
                raise ValueError(f'Fixture family crosses splits: {family}.')
            assigned[family] = split
            splits[split].append(case)
    return splits


def _download(url: str, target: Path, digest: str | None = None):
    with urlopen(url, timeout=20) as response:
        content = response.read(10_485_761)
    if len(content) > 10_485_760 or (digest and hashlib.sha256(content).hexdigest() != digest):
        raise ValueError(f'Download failed integrity checks for {target.name}.')
    target.write_bytes(content)


def fixtures(cache: Path, split: str, download: bool, private_answers: Path | None, private_dir: Path | None):
    plan = read_json(PLAN)
    root = f"https://huggingface.co/datasets/{plan['dataset']}/resolve/{plan['revision']}/corpus/v1"
    cache.mkdir(parents=True, exist_ok=True)
    manifest_path = cache / f"manifest-{plan['revision']}.json"
    if not manifest_path.exists() and download:
        _download(f'{root}/manifest.json', manifest_path, plan['manifest_sha256'])
    manifest = json.loads(verified_bytes(manifest_path, plan['manifest_sha256']))
    public_cases = _cases_by_split(plan, manifest)[split]
    for case in public_cases:
        if not re.fullmatch(r'documents/[a-z0-9._-]+', case['file']):
            raise ValueError('Unexpected public fixture path.')
        target = checked_path(cache, Path(case['file']).name)
        if not target.exists() and download:
            _download(f"{root}/{case['file']}", target, case['sha256'])
        yield case, target

    if private_answers:
        if split != 'regression' or private_dir is None:
            raise ValueError('Private answers require a private directory and the regression split.')
        inputs = read_json(private_answers)
        ids = {case['doc_id'] for case in public_cases}
        for case in inputs:
            if case['doc_id'] in ids:
                raise ValueError('Private fixture IDs must be unique.')
            ids.add(case['doc_id'])
            yield case, checked_path(private_dir, case['file'])
