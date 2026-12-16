"""Read-only demo audit. Python 3.10+. Add --score-validation in the project data05 environment."""
import argparse
import hashlib
import json
import math
from pathlib import Path
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
OLD = HERE / 'evidence/01-original'
NEW = HERE / 'evidence/02-ensemble'
ROOT = HERE.parents[2]
FILES = ['01-ocr-rules/rules-lir.json', '02-layoutlmv3-600/layoutlmv3-lir.json',
         '03-ensemble-spots/ensemble-spots-lir.json', '04-ensemble-priced/ensemble-priced-lir.json']


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    with path.open('rb') as stream:
        sha = hashlib.sha256()
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            sha.update(chunk)
        return sha.hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def audit():
    original = read(OLD / 'summary.json')
    summary = read(NEW / 'summary.json')
    lock = read(NEW / 'lock.json')
    require(digest(OLD / 'candidate-600.json') == original['model_lock_sha256'], 'Candidate changed')
    require(digest(NEW / 'lock.json') == summary['lock_sha256'], 'Ensemble lock changed')
    require(digest(NEW / 'layout-input-lock.json') == lock['previous_lock_sha256'], 'Layout lock changed')
    require(original['archive_sha256'] == lock['test_sha256'], 'Different test archive fingerprints')
    expected = [original['methods'][m]['predictions_sha256'] for m in ('rules', 'layoutlmv3')]
    expected.extend(summary['prediction_files'][Path(name).name]['sha256'] for name in FILES[2:])
    models = []
    for n, name in enumerate(FILES):
        path = HERE / 'predictions' / name
        require(digest(path) == expected[n], f'Prediction checksum mismatch for {name}')
        records = read(path)
        require(len(records) == 1000 and (not models or records.keys() == models[0].keys()), 'ID mismatch')
        fields = [f for row in records.values() for f in row]
        types = {f['fieldtype'] for f in fields}
        if n < 2:
            require(types == set(original['scored_field_scope']), 'Four-field scope changed')
        for f in fields:
            x, y, r, b = f['bbox']
            require(0 <= x <= r <= 1 and 0 <= y <= b <= 1 and 'text' not in f, 'Invalid box or text')
            require(all(type(f[k]) is int and f[k] >= 0 for k in ('page', 'line_item_id')), 'Bad page or row')
            require(math.isfinite(f.get('score', 0)), 'Bad score')
        empty = sum(not row for row in records.values())
        print(f'PASS   {path.name:29}  1,000 IDs   {len(fields):6,} fields   {empty:3} empty   {len(types):2} types')
        models.append(records)
    a, b = models[2:]
    changed = [i for i in a if a[i] != b[i]]
    def others(row):
        return [f for f in row if f['fieldtype'] != 'line_item_date']
    require(all(others(a[i]) == others(b[i]) for i in changed), 'Unexpected non-date change')
    extra = sum(len(b[i]) - len(a[i]) for i in changed)
    require((len(changed), extra) == (10, 69), 'Unexpected paired export difference')
    print(f'PASS   Ensemble pair differs on {len(changed)} documents with {extra} extra date fields.')
    print('Checksums match local export records. Test accuracy requires the private RRC evaluator.')
    return models


def archives(models):
    folder = ROOT / '.local-data/docile'
    test, dev = folder / 'test.zip', folder / 'annotated-trainval.zip'
    lock = read(NEW / 'lock.json')
    require(digest(test) == lock['test_sha256'] and digest(dev) == lock['inputs']['archive_sha256'],
            'Archive fingerprints differ')
    with ZipFile(test) as t, ZipFile(dev) as d:
        train = set(json.loads(d.read('train.json')))
        val = set(json.loads(d.read('val.json')))
        ids = set(json.loads(t.read('test.json')))
        require((len(train), len(val), len(ids)) == (5180, 500, 1000), 'Unexpected split sizes')
        require(not train & val and not ids & (train | val) and ids == models[0].keys(), 'Split mismatch')
        for i in ids:
            ann = json.loads(t.read(f'annotations/{i}.json'))
            require(not ann.get('line_item_extractions'), 'Unexpected test annotations')
            require(t.getinfo(f'pdfs/{i}.pdf').file_size and t.getinfo(f'ocr/{i}.json').file_size, 'Missing input')
            for model in models:
                require(all(f['page'] < ann['metadata']['page_count'] for f in model[i]), 'Page out of range')
    print('PASS   Verified archive hashes, 5,180 / 500 / 1,000 disjoint IDs, test pages, PDFs and OCR.')
    return dev, sorted(val)


def rescore(archive, ids):
    from docile.dataset import CachingConfig, Dataset, Field
    from docile.evaluation import evaluate_dataset
    scope = set(read(OLD / 'summary.json')['scored_field_scope'])
    with ZipFile(archive) as source:
        labels = [f['fieldtype'] for i in ids
                  for f in json.loads(source.read(f'annotations/{i}.json'))['line_item_extractions']]
    shared = sum(k in scope for k in labels)
    require((shared, len(labels)) == (6336, 10643), 'Unexpected validation coverage')
    ceiling = 2 * shared / (shared + len(labels))
    print(f'VALIDATION ONLY   Four types cover {shared:,} of {len(labels):,} reference fields.')
    print(f'Perfect predictions limited to those types would reach {ceiling:.2%} full-label F1.')
    base = ROOT / '.local-runs/docile-organizer-reproduction/boundary-rows-20261215-232508'
    require(digest(base / 'comparison.json') == read(NEW / 'lock.json')['study_sha256'], 'Study changed')
    path = base / 'priced-predictions.json'
    require(digest(path) == read(base / 'comparison.json')['outputs_sha256'][path.name], 'Predictions changed')
    pred = {i: [Field.from_dict(f) for f in row] for i, row in read(path).items()}
    require(set(pred) == set(ids), 'Expected all 500 validation documents')
    data = Dataset('demo-validation', archive, docids=ids, load_annotations=False, load_ocr=False,
                   cache_images=CachingConfig.OFF)
    m = evaluate_dataset(data, {}, pred).get_metrics('lir')
    expected = read(NEW / 'full-validation.json')['cohorts']['validation']['scores']['priced']
    require(all(m[k] == expected[k] for k in ('TP', 'FP', 'FN', 'f1')), 'Score mismatch')
    print(f"VALIDATION ONLY   TP {m['TP']}  FP {m['FP']}  FN {m['FN']}  micro-F1 {m['f1']:.4%}")
    print('This replay uses cached development predictions and local validation labels.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archives', action='store_true')
    parser.add_argument('--score-validation', action='store_true')
    args = parser.parse_args()
    try:
        records = audit()
        if args.archives or args.score_validation:
            dev, val = archives(records)
            if args.score_validation:
                rescore(dev, val)
    except (ValueError, KeyError, OSError, ImportError) as error:
        parser.exit(1, f'Check failed. {error}\n')
