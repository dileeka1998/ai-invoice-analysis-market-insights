"""Freeze and export a paired DocILE test comparison using one organizer inference run."""
from argparse import ArgumentParser
from collections import Counter
import json
from math import isfinite
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from research.data.prepare_docile_pilot import write_json
from research.model.layoutlmv3_inputs import MODEL_DIR
from research.model.train_invoice_model import ARCHIVE, sha256_file
from tools.docile_blind_export import TEST_ARCHIVE, test_ids
from tools.docile_organizer_reproduction import (
    CHECKPOINT, organizer_source, poppler_directory, run_organizer_inference,
)


DESCRIPTION = 'line_item_description'
SUBMISSION_KEYS = ('page', 'bbox', 'fieldtype', 'line_item_id', 'score', 'use_only_for_ap')
RULE_FILES = (
    'docile_organizer_test_pair.py', 'docile_organizer_reproduction.py',
    'docile_within_row_merge_trial.py', 'docile_row_grouping_trial.py',
    'docile_organizer_finetune.py',
)


def freeze_inputs(args, upstream, revision, poppler, checkpoint):
    import torch
    import transformers

    # Check out-of-tree organizer code and rendering binaries as well as the local repair rule.
    dirty = subprocess.check_output(
        ['git', '-C', str(upstream), 'status', '--porcelain', '--untracked-files=no'], text=True
    )
    if dirty.strip():
        raise ValueError('The organizer source checkout has tracked changes.')
    baseline = json.loads((args.baseline_run / 'comparison.json').read_bytes())
    development = json.loads(args.development_report.read_bytes())
    checkpoint_hash = sha256_file(checkpoint / 'pytorch_model.bin')
    if (baseline['documents'] != 500 or development['documents'] != 500
            or baseline['upstream_revision'] != revision
            or not baseline['checkpoint_sha256'] == checkpoint_hash == development['checkpoint_sha256']
            or 'neighbor_column_check' not in development['rules']):
        raise ValueError('Use the reproduced organizer checkpoint and the full column-check development report.')
    return {
        'protocol': 'frozen organizer vs frozen organizer with within-row column check',
        'upstream_revision': revision,
        'torch_version': torch.__version__,
        'transformers_version': transformers.__version__,
        'organizer_checkpoint_sha256': checkpoint_hash,
        'test_archive_sha256': sha256_file(TEST_ARCHIVE),
        'development_report_sha256': sha256_file(args.development_report),
        'baseline_report_sha256': sha256_file(args.baseline_run / 'comparison.json'),
        'source_sha256': {name: sha256_file(Path(__file__).with_name(name)) for name in RULE_FILES},
        'processor_sha256': {path.name: sha256_file(path) for path in sorted(MODEL_DIR.iterdir())
                             if path.suffix in ('.json', '.txt')},
        'poppler_sha256': {name: sha256_file(Path(shutil.which(name, path=poppler)))
                           for name in ('pdfinfo', 'pdftoppm')},
    }


def make_submission(dataset, records):
    from docile.dataset import Field, LIR_FIELDTYPES
    from docile.evaluation.evaluate import _validate_predictions

    submission = {}
    fields = {}
    if records.keys() != set(dataset.docids):
        raise ValueError('The prediction files must cover the same test invoices.')
    for document in dataset:
        page_count = document.page_count
        docid = document.docid
        submission[docid] = [
            {key: record[key] for key in SUBMISSION_KEYS if key in record and record[key] is not None}
            for record in records[docid]
        ]
        parsed = [Field.from_dict(record) for record in submission[docid]]
        for field in parsed:
            if (field.fieldtype not in LIR_FIELDTYPES or type(field.page) is not int
                    or not 0 <= field.page < page_count or type(field.line_item_id) is not int
                    or field.line_item_id < 0 or (field.score is not None and not isfinite(field.score))):
                raise ValueError(f'Invalid line-item prediction on {docid}.')
        fields[docid] = parsed
    _validate_predictions(dataset, {'lir': fields})
    return submission


def paired_export(args, source, checkpoint, poppler, lock):
    from docile.dataset import CachingConfig, Dataset
    from docile.evaluation.pcc import get_document_pccs
    import torch

    from tools.docile_within_row_merge_trial import repair_descriptions

    with ZipFile(TEST_ARCHIVE) as test, ZipFile(ARCHIVE) as development:
        all_ids = test_ids(test, development)
    ids = all_ids[:5] if args.smoke else all_ids
    dataset = Dataset('organizer-test-smoke' if args.smoke else 'organizer-official-test', TEST_ARCHIVE, docids=ids,
                      load_annotations=False, load_ocr=False,
                      cache_images=CachingConfig.MEMORY if args.smoke else CachingConfig.OFF)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    torch.set_num_threads(4)
    with TemporaryDirectory(dir=args.output.parent) as temp:
        tmp = Path(temp)
        inference = tmp / 'inference'
        run_organizer_inference(source, dataset, checkpoint, inference, poppler,
                                split='test', archive=TEST_ARCHIVE, evaluate=False)
        frozen = json.loads((inference / 'test_predictions_LIR.json').read_bytes())
        if frozen.keys() != set(ids):
            raise ValueError('Organizer inference did not cover the expected test invoices.')
        adapted, decisions = {}, {}
        blocked_reasons = Counter()
        for document in dataset:
            docid = document.docid
            original = frozen[docid]
            with document:
                blocked = []
                repaired, joins = repair_descriptions(original, get_document_pccs(document), blocked=blocked)
            if ([item for item in original if item['fieldtype'] != DESCRIPTION]
                    != [item for item in repaired if item['fieldtype'] != DESCRIPTION]
                    or {(item['page'], item['line_item_id']) for item in original}
                    != {(item['page'], item['line_item_id']) for item in repaired}
                    or bool(joins) != (repaired != original)):
                raise ValueError('The paired repair changed a non-description field or row membership.')
            adapted[docid] = repaired
            if joins:
                decisions[docid] = joins
            blocked_reasons.update(item['reason'] for item in blocked)
        staged = tmp / 'export'
        files = {}
        for name, records in (('organizer-frozen-lir.json', frozen), ('organizer-column-merge-lir.json', adapted)):
            submission = make_submission(dataset, records)
            write_json(staged / name, submission)
            files[name] = {'sha256': sha256_file(staged / name), 'fields': sum(map(len, submission.values()))}
        report = {
            'scope': 'official-test-export-smoke' if args.smoke else 'official-test-paired-export',
            'documents': len(ids), 'full_test_documents': len(all_ids),
            'eligible_for_full_test_submission': not args.smoke,
            'lock_sha256': sha256_file(args.lock), 'upstream_revision': lock['upstream_revision'],
            'documents_changed': len(decisions), 'joins_applied': sum(map(len, decisions.values())),
            'blocked_join_reasons': dict(blocked_reasons), 'prediction_files': files,
        }
        write_json(staged / 'merge-decisions.json', decisions)
        write_json(staged / 'summary.json', report)
        staged.rename(args.output)
    print(json.dumps(report, indent=2))
    print(f'Paired test exports: {args.output}')


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--upstream', type=Path, required=True)
    parser.add_argument('--baseline-run', type=Path, required=True)
    parser.add_argument('--development-report', type=Path, required=True)
    parser.add_argument('--poppler-dir', type=Path)
    commands = parser.add_subparsers(dest='command', required=True)
    freeze = commands.add_parser('freeze')
    freeze.add_argument('--output', type=Path, required=True)
    export = commands.add_parser('export')
    export.add_argument('--lock', type=Path, required=True)
    export.add_argument('--output', type=Path, required=True)
    export.add_argument('--smoke', action='store_true', help='Export only five deterministic test invoices.')
    args = parser.parse_args()
    if args.output.exists():
        parser.error('Choose a new lock file or export directory.')
    upstream = args.upstream.resolve()
    source, revision = organizer_source(upstream)
    poppler = poppler_directory(args.poppler_dir, upstream)
    checkpoint = args.baseline_run / CHECKPOINT
    lock = freeze_inputs(args, upstream, revision, poppler, checkpoint)
    if args.command == 'freeze':
        write_json(args.output, lock)
        print(f'Test export lock: {args.output}')
    else:
        if lock != json.loads(args.lock.read_bytes()):
            raise ValueError('The checkpoint, inputs, environment, or repair rule differ from the frozen export lock.')
        paired_export(args, source, checkpoint, poppler, lock)


if __name__ == '__main__':
    main()
