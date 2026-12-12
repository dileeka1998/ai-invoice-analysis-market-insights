"""Run or compare a fixed invoice regression and holdout suite."""
import argparse
from collections import Counter
from hashlib import sha256
from importlib.metadata import version
import json
from pathlib import Path
from subprocess import check_output
from time import monotonic
from types import SimpleNamespace

from .corpus import MEDIA_TYPES, PLAN, fixtures, read_json, verified_bytes
from .scoring import score_headers, score_rows


def baseline_record(job):
    from services.extraction.numbered_tables import numbered_table_rows
    from services.extraction.ocr import read_upload
    from services.extraction.predictions import extract, initial_record

    deadline = monotonic() + 60
    ocr = read_upload(job.content, job.media_type, deadline)
    raw = extract(job, deadline, 'comparison', ocr=ocr)
    record = initial_record(raw, ocr)
    if rows := numbered_table_rows(job, ocr, record['lineItems'], deadline):
        record['lineItems'] = rows
    return record, ocr


def baseline(job):
    record, ocr = baseline_record(job)
    return record, sum(map(len, ocr.pages))


def _write(path: Path, report):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
        stream.write('\n')


def run(args):
    if args.output.exists():
        raise ValueError('Choose a new output file to preserve previous runs.')
    cases = list(fixtures(args.cache, args.split, args.download, args.private_answers, args.private_dir))
    before = monotonic()
    if args.engine == 'paddle':
        from .paddle_candidate import PaddleCandidate

        infer = PaddleCandidate()
        runtime = {package: version(package) for package in ('paddleocr', 'paddlepaddle', 'paddlex')}
    else:
        infer = baseline
        runtime = {'tesseract': check_output(['tesseract', '--version'], text=True).splitlines()[0]}
    if args.engine == 'fallback':
        from .fallback import Fallback

        infer = Fallback(baseline_record)
        runtime.update({package: version(package) for package in ('paddleocr', 'paddlepaddle', 'paddlex')})
    setup_seconds = round(monotonic() - before, 3)

    results = []
    totals = Counter()
    for case, path in cases:
        content = verified_bytes(path, case['sha256'])
        id = case['doc_id']
        job = SimpleNamespace(id=id, sha256=case['sha256'].lower(), content=content,
                              media_type=MEDIA_TYPES[path.suffix.lower()])
        print(f'Processing {id} with {args.engine}', flush=True)
        started = monotonic()
        record, ocr_results = infer(job)
        elapsed = round(monotonic() - started, 3)
        expected = case['expected']
        metrics = score_headers(expected, record['headerFields'], case.get('total_label',
            'amount_due' if id.startswith('currency-dual-') else 'amount_total_gross'))
        if 'lines' in expected:
            metrics.update(score_rows(expected['lines'], record['lineItems']))
        totals.update(metrics)
        answers = json.dumps(expected, sort_keys=True).encode('utf-8')
        results.append({'id': id, 'category': case.get('category'), 'sha256': job.sha256, 'seconds': elapsed,
                        'answers_sha256': sha256(answers).hexdigest(), 'ocr_results': ocr_results,
                        'metrics': metrics})
        if args.engine == 'fallback':
            results[-1]['fallback'] = infer.diagnostics
        print(f'{id}: {metrics.get("exact_rows", 0)}/{metrics.get("expected_rows", 0)} exact rows, {elapsed}s', flush=True)
    _write(args.output, {'engine': args.engine, 'runtime': runtime, 'split': args.split,
                         'plan_sha256': sha256(PLAN.read_bytes()).hexdigest(), 'setup_seconds': setup_seconds,
                         'totals': dict(totals), 'files': results})


def compare(args):
    first, second = read_json(args.first), read_json(args.second)
    def comparison_key(report):
        cases = [(file['id'], file['sha256'], file['answers_sha256']) for file in report['files']]
        return report['split'], report['plan_sha256'], cases

    if comparison_key(first) != comparison_key(second):
        raise ValueError('The two reports must use the same split, fixture files, and answers.')
    if first['engine'] == second['engine']:
        raise ValueError('Compare reports for two different engines.')
    metrics = sorted(first['totals'].keys() | second['totals'].keys())
    print(f"{'Metric':<23} {first['engine']:>12} {second['engine']:>12}")
    for name in metrics:
        print(f"{name:<23} {first['totals'].get(name, 0):>12} {second['totals'].get(name, 0):>12}")
    for report in (first, second):
        total = sum(file['seconds'] for file in report['files'])
        print(f"{report['engine']} elapsed {total:.2f}s, plus {report['setup_seconds']:.2f}s startup.")
    print('Per-invoice changes (second minus first)')
    for old, new in zip(first['files'], second['files'], strict=True):
        print(old['id'], *(f"{name}: {new['metrics'].get(name, 0) - old['metrics'].get(name, 0):+d}"
                           for name in ('exact_rows', 'correct_cells', 'correct_headers')))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)
    task = commands.add_parser('run')
    task.add_argument('--engine', choices=('baseline', 'paddle', 'fallback'), required=True)
    task.add_argument('--split', choices=('regression', 'holdout'), required=True)
    task.add_argument('--cache', type=Path, required=True)
    task.add_argument('--download', action='store_true')
    task.add_argument('--private-answers', type=Path)
    task.add_argument('--private-dir', type=Path)
    task.add_argument('--output', type=Path, required=True)
    task.set_defaults(action=run)
    task = commands.add_parser('compare')
    task.add_argument('first', type=Path)
    task.add_argument('second', type=Path)
    task.set_defaults(action=compare)
    args = parser.parse_args()
    try:
        args.action(args)
    except (OSError, ValueError) as error:
        parser.exit(1, f'{error}\n')


if __name__ == '__main__':
    main()
