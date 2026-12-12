"""Freeze and verify EVAL-01 inputs without scoring the reserved invoices."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from research.baseline.run_invoice_baseline import RULES_REVISION, development_ids
from research.data.audit_docile_splits import read_ids
from research.data.invoice_labels import HEADER_LABELS, LINE_ITEM_LABELS
from research.data.prepare_docile_pilot import ROOT, write_json
from research.data.shared_ocr import OCR_REVISION, PREPARATION, fitting_pilot_ids
from research.evaluation.tune_cutoffs import CANDIDATES, checked_run
from research.model.layoutlmv3_inputs import MAX_TOKENS
from research.model.layoutlmv3_windows import DEFAULT_OVERLAP
from research.model.predict_windowed import RECONCILED_CONFIGURATION
from research.model.train_invoice_model import ARCHIVE, private_run, sha256_file, verified_checkpoint

OUTPUT = ARCHIVE.parent / 'eval01-freeze-v1'
DATA04 = ARCHIVE.parent / 'evaluation-v1'
FINAL_SPLITS = {'primary_unseen_layout_ids': 91, 'secondary_familiar_layout_ids': 247}
ENVIRONMENTS = {'inference': '.venv-data02', 'scoring': '.venv-data05'}
BUDGET = {
    'startup_seconds': 180, 'document_seconds': 120, 'working_set_bytes': 6 * 1024**3,
    'threads': 4, 'workers': 1, 'batch_size': 1, 'primary_repetitions': 3, 'warmup_documents': 5,
}


def runtime_inventory(environment: str) -> dict:
    python = ROOT / environment / 'Scripts' / 'python.exe'
    command = (
        'import importlib.metadata as m, json, platform; '
        'print(json.dumps({"python": platform.python_version(), '
        '"packages": {d.metadata["Name"].lower():d.version for d in m.distributions()}}))'
    )
    result = subprocess.run([str(python), '-c', command], check=True, capture_output=True, text=True)
    return json.loads(result.stdout)


def reserved_membership() -> dict[str, dict]:
    audit_path = DATA04 / 'audit.json'
    audit = json.loads(audit_path.read_bytes())
    if audit['status'] != 'frozen':
        raise ValueError('DATA-04 evaluation split is not frozen.')
    with ZipFile(ARCHIVE) as archive:
        fitting, tuning = development_ids(PREPARATION, archive)
        reserved = read_ids(archive.read('val.json'), 'release reserved split')
        eligible = read_ids((DATA04 / 'manifests' / 'eligible_reserved_ids.json').read_bytes(), 'eligible')
        sets = {}
        fingerprints = {}
        for name, count in FINAL_SPLITS.items():
            path = DATA04 / 'manifests' / f'{name}.json'
            values = read_ids(path.read_bytes(), name)
            if len(values) != count or audit['manifest_counts'][name] != count or not values <= reserved:
                raise ValueError(f'{name} differs from the frozen evaluation membership.')
            if values & (set(fitting) | set(tuning)):
                raise ValueError('Development and evaluation IDs overlap.')
            for doc in values:
                for member in (f'pdfs/{doc}.pdf', f'ocr/{doc}.json', f'annotations/{doc}.json'):
                    if archive.getinfo(member).file_size == 0:
                        raise ValueError('A reserved archive member is empty.')
            sets[name] = values
            fingerprints[name] = {'file': path.relative_to(ROOT).as_posix(), 'sha256': sha256_file(path), 'count': count}
        primary, secondary = sets.values()
        if primary & secondary or (primary | secondary) != eligible:
            raise ValueError('The evaluation subsets must be disjoint and cover the frozen eligible set.')
    return fingerprints


def resource_report(path: Path, method: str, checkpoint_hash: str) -> dict:
    report = json.loads(path.read_bytes())
    if (
        report['method'] != method or report['split'] != 'fitting-pilot'
        or report['threads'] != BUDGET['threads'] or report['warmup_documents'] != BUDGET['warmup_documents']
        or report['measured_documents'] < 1
        or not (0 <= report['startup_seconds'] < BUDGET['startup_seconds'])
        or not (0 <= report['max_document_seconds'] < BUDGET['document_seconds'])
        or not (0 < report['peak_process_working_set_bytes'] < BUDGET['working_set_bytes'])
        or (method == 'model' and report['checkpoint_sha256'] != checkpoint_hash)
    ):
        raise ValueError(f'The {method} fitting preflight did not meet the evaluation budgets.')
    return report


def source_paths():
    directories = ('contracts', 'research/baseline', 'research/data', 'research/model', 'research/evaluation')
    files = [path for name in directories for path in (ROOT / name).rglob('*')
             if path.is_file() and path.suffix in ('.py', '.json')]
    return sorted(files + [ROOT / 'docs' / 'EVALUATION_PROTOCOL.md'])


def source_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b'\r\n', b'\n')).hexdigest()


def local_artifact(path: Path) -> str:
    path = path.resolve()
    path.relative_to((ROOT / '.local-runs').resolve())
    return path.relative_to(ROOT).as_posix()


def build_manifest(model_run: Path, window_run: Path, rules_report: Path, model_report: Path) -> dict:
    model_run = private_run(model_run)
    window_run = checked_run(window_run, 'model04')
    checkpoint, training = verified_checkpoint(model_run)
    checkpoint_hash = training['checkpoint_sha256']
    if training['completed_steps'] != 300:
        raise ValueError('This protocol uses the development checkpoint trained for 300 updates.')
    fitting_ids = read_ids((model_run / 'fitting_ids.json').read_bytes(), 'checkpoint fitting IDs')
    with ZipFile(ARCHIVE) as archive:
        fitting, tuning = development_ids(PREPARATION, archive)
        if len(fitting_ids) != 300 or not fitting_ids <= set(fitting):
            raise ValueError('The checkpoint training sample differs from fitting.')

    sweep_path = window_run / 'cutoff-sweep.json'
    summary_path = window_run / 'summary.json'
    sweep = json.loads(sweep_path.read_bytes())
    summary = json.loads(summary_path.read_bytes())
    ids = summary['source_document_ids']
    if (
        sweep['checkpoint_sha256'] != checkpoint_hash or summary['checkpoint_sha256'] != checkpoint_hash
        or sweep['window_run_sha256'] != sha256_file(summary_path)
        or sweep['dataset'] != 'tuning' or summary['split'] != 'tuning'
        or summary['configuration_id'] != RECONCILED_CONFIGURATION
        or summary['archive_sha256'] != training['archive_sha256']
        or summary['max_model_tokens'] != MAX_TOKENS or summary['overlap_tokens'] != DEFAULT_OVERLAP
        or len(ids) != len(set(ids)) or len(ids) != sweep['documents'] or len(ids) != 48
        or not set(ids) <= set(tuning)
        or tuple(row['cutoff'] for row in sweep['candidates']) != CANDIDATES
    ):
        raise ValueError('Confidence selection does not match the frozen method and development sample.')
    for task in ('KILE', 'LIR'):
        best = max(sweep['candidates'], key=lambda row: (row['tasks'][task]['f1'], -row['cutoff']))
        if sweep['selected'][task] != best['cutoff']:
            raise ValueError('Recorded cutoff differs from the documented selection rule.')

    settings = {
        'schema': 'eval01-freeze-v1',
        'base_git_revision': subprocess.run(
            ['git', 'rev-parse', 'HEAD'], cwd=ROOT, check=True, capture_output=True, text=True,
        ).stdout.strip(),
        'archive_sha256': training['archive_sha256'],
        'workload': reserved_membership(),
        'methods': {
            'rules': {'revision': RULES_REVISION, 'cutoffs': {'KILE': 0, 'LIR': 0}},
            'layoutlmv3': {
                'revision': RECONCILED_CONFIGURATION, 'base_model': training['base_model'],
                'checkpoint_sha256': checkpoint_hash, 'checkpoint': local_artifact(checkpoint),
                'training_seed': training['seed'], 'training_updates': training['completed_steps'],
                'cutoffs': sweep['selected'], 'max_tokens': MAX_TOKENS, 'overlap': DEFAULT_OVERLAP,
            },
        },
        'ocr': {'revision': OCR_REVISION, 'scoring_geometry': 'cached snapped OCR'},
        'scoring': {
            'labels': {'KILE': list(HEADER_LABELS), 'LIR': list(LINE_ITEM_LABELS)},
            'scorer': 'docile-benchmark==0.3.5', 'pcc_iou': 1.0,
            'primary': 'primary unseen-layout LIR micro-F1 delta, model minus rules',
            'lir_eligibility': 'one or more gold fields in selected LIR labels',
            'bootstrap': {'paired_document_resamples': 10000, 'seed': 20261208, 'confidence': 0.95},
        },
        'failure_policy': {
            'attempts_per_document': 1, 'failed_prediction_list': 'empty',
            'partial_predictions': 'completed pages only', 'score_all_eligible': True,
        },
        'resource_budget': BUDGET,
        'warmup_order': fitting_pilot_ids(PREPARATION)[:BUDGET['warmup_documents']],
        'preflight': {
            'rules': resource_report(rules_report, 'rules', checkpoint_hash),
            'model': resource_report(model_report, 'model', checkpoint_hash),
        },
        'runtimes': {role: runtime_inventory(env) for role, env in ENVIRONMENTS.items()},
        'sources': {path.relative_to(ROOT).as_posix(): source_hash(path) for path in source_paths()},
        'evidence': {
            'sweep': {'file': local_artifact(sweep_path), 'sha256': sha256_file(sweep_path)},
            'rules_preflight': local_artifact(rules_report), 'model_preflight': local_artifact(model_report),
            'data04_audit_sha256': sha256_file(DATA04 / 'audit.json'),
        },
    }
    if settings['preflight']['rules']['platform'] != settings['preflight']['model']['platform']:
        raise ValueError('Both development resource checks must use the same platform.')
    scoring = settings['runtimes']['scoring']['packages']
    if scoring.get('docile-benchmark') != '0.3.5':
        raise ValueError('Expected the pinned DocILE scorer in the scoring environment.')
    inference = settings['runtimes']['inference']['packages']
    if any(inference.get(name.lower()) != expected for name, expected in training['packages'].items()):
        raise ValueError('The inference environment differs from the recorded training packages.')
    return settings


def publish(manifest: dict):
    if OUTPUT.exists():
        raise ValueError('EVAL-01 already has a frozen manifest. Use verification to check it.')
    with TemporaryDirectory(dir=OUTPUT.parent) as temporary:
        staged = Path(temporary) / 'freeze'
        path = staged / 'manifest.json'
        write_json(path, manifest)
        (staged / 'manifest.sha256').write_text(sha256_file(path) + '\n', encoding='ascii')
        staged.rename(OUTPUT)


def verify() -> dict:
    path = OUTPUT / 'manifest.json'
    if sha256_file(path) != (OUTPUT / 'manifest.sha256').read_text(encoding='ascii').strip():
        raise ValueError('The local freeze manifest was modified after publication.')
    manifest = json.loads(path.read_bytes())
    if manifest['schema'] != 'eval01-freeze-v1':
        raise ValueError('Unrecognized EVAL-01 manifest schema.')
    checkpoint = ROOT / manifest['methods']['layoutlmv3']['checkpoint']
    _, training = verified_checkpoint(private_run(checkpoint.parent))
    if manifest['archive_sha256'] != training['archive_sha256']:
        raise ValueError('The archive differs from the EVAL-01 freeze.')
    if manifest['methods']['layoutlmv3']['checkpoint_sha256'] != training['checkpoint_sha256']:
        raise ValueError('The model weights differ from the EVAL-01 freeze.')
    sweep = manifest['evidence']['sweep']
    if sha256_file(ROOT / sweep['file']) != sweep['sha256']:
        raise ValueError('The tuning evidence differs from the EVAL-01 freeze.')
    if reserved_membership() != manifest['workload']:
        raise ValueError('The evaluation workload differs from the EVAL-01 freeze.')
    if sha256_file(DATA04 / 'audit.json') != manifest['evidence']['data04_audit_sha256']:
        raise ValueError('The DATA-04 audit differs from the EVAL-01 freeze.')
    for relative, expected in manifest['sources'].items():
        if source_hash(ROOT / relative) != expected:
            raise ValueError(f'Frozen source changed: {relative}')
    for role, environment in ENVIRONMENTS.items():
        if runtime_inventory(environment) != manifest['runtimes'][role]:
            raise ValueError(f'Frozen {role} environment changed.')
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    freeze = commands.add_parser('freeze')
    for name in ('model-run', 'window-run', 'rules-report', 'model-report'):
        freeze.add_argument(f'--{name}', type=Path, required=True)
    commands.add_parser('verify')
    args = parser.parse_args()
    if args.command == 'freeze':
        if OUTPUT.exists():
            parser.error('EVAL-01 already has a freeze. Use verify to check it.')
        manifest = build_manifest(args.model_run, args.window_run, args.rules_report, args.model_report)
        publish(manifest)
    else:
        manifest = verify()
    print(f'EVAL-01 manifest: {(OUTPUT / "manifest.json").relative_to(ROOT)}')
    print('Workload:', {name: row['count'] for name, row in manifest['workload'].items()})
    print('LayoutLMv3 cutoffs:', manifest['methods']['layoutlmv3']['cutoffs'])


if __name__ == '__main__':
    main()
