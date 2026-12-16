"""Export the recovery candidate for the previously scored official DocILE test."""
from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from uuid import uuid4
from zipfile import ZipFile

from contracts.docile_adapter import to_docile
from research.data.invoice_labels import LINE_ITEM_LABELS
from research.data.prepare_docile_pilot import write_json
from research.data.shared_ocr import decode_ocr
from research.evaluation.eval02_worker import attempt
from research.evaluation.prediction_policy import evaluation_view
from research.model.train_invoice_model import ARCHIVE, sha256_file

from .docile_amount_recovery import to_docile_recovered_lir
from .docile_blind_export import TEST_ARCHIVE, model_prediction, test_ids
from .layoutlmv3_retrospective import LOCK, ROOT, STUDY, read


RECOVERY_SOURCES = (
    'tools/docile_recovery_export.py', 'tools/docile_amount_recovery.py',
    'tools/invoice_benchmark/model_amount_columns.py', 'tools/invoice_benchmark/split_model_amounts.py',
)


def portal_fields(fields):
    return [{key: value for key, value in field.items() if key != 'text'}
            for field in fields if field['fieldtype'] in LINE_ITEM_LABELS]


def run(previous, smoke):
    scope = 'fitting-smoke' if smoke else 'official-test'
    archive_path = ARCHIVE if smoke else TEST_ARCHIVE
    prior_summary = read(previous / 'summary.json')
    if (prior_summary['scope'] != scope or prior_summary['model_lock_sha256'] != sha256_file(LOCK)
            or prior_summary['archive_sha256'] != sha256_file(archive_path)
            or tuple(prior_summary['scored_field_scope']) != LINE_ITEM_LABELS):
        raise ValueError('The previous export does not match this archive, checkpoint lock, and mode.')
    prior_path = previous / 'layoutlmv3-lir.json'
    prior = prior_summary['methods']['layoutlmv3']
    if sha256_file(prior_path) != prior['predictions_sha256']:
        raise ValueError('The previous predictions differ from their recorded fingerprint.')
    original = read(prior_path)
    if len(original) != prior_summary['documents'] or (smoke and len(original) != 2):
        raise ValueError('The previous predictions do not cover the recorded workload.')
    settings = read(LOCK)['methods']['layoutlmv3']
    if settings['training_updates'] != 600 or sha256_file(ROOT / settings['checkpoint']) != settings['checkpoint_sha256']:
        raise ValueError('The selected 600-update checkpoint differs from the recorded fingerprint.')

    run_id = f'recovery-{scope}-{uuid4().hex}'
    output = STUDY / run_id
    recovery_hashes = {name: sha256_file(ROOT / name) for name in RECOVERY_SOURCES}
    predictions, statuses, changes = {}, Counter(), Counter()
    disagreements = 0
    started = perf_counter()
    with ZipFile(archive_path) as archive:
        if smoke:
            ids = sorted(original)
        else:
            with ZipFile(ARCHIVE) as trainval:
                ids = test_ids(archive, trainval)
        if set(ids) != original.keys():
            raise ValueError('The previous predictions differ from the selected workload.')
        predict = model_prediction(settings, 4)
        for index, docid in enumerate(ids, 1):
            result = attempt(archive, 'layoutlmv3', settings, predict,
                             {'docid': docid, 'run_id': f'{run_id}-{index}'}, lambda _metrics: None)
            record = json.loads(result['record_json'])
            statuses[record['processing']['status']] += 1
            view = evaluation_view(record, settings['cutoffs']['KILE'], settings['cutoffs']['LIR'])
            disagreements += portal_fields(to_docile(view, 'LIR')[docid]) != original[docid]
            if view['processing']['status'] in ('completed', 'partial'):
                ocr = decode_ocr(archive.read(f'ocr/{docid}.json'))
                recovered, stats = to_docile_recovered_lir(view, ocr)
                predictions[docid] = portal_fields(recovered[docid])
                changes.update(stats)
            else:
                predictions[docid] = []
            if index % 25 == 0 or index == len(ids):
                print(f'LayoutLMv3 + recovery: {index}/{len(ids)} exports', flush=True)

    if disagreements:
        raise ValueError(f'Original predictions differed on {disagreements} documents. No submission file saved.')
    if statuses != Counter(prior['statuses']):
        raise ValueError('Extraction statuses differ from the original run.')
    if any(sha256_file(ROOT / name) != fingerprint for name, fingerprint in recovery_hashes.items()):
        raise ValueError('Recovery source files changed during export.')
    with TemporaryDirectory(dir=STUDY) as temporary:
        staged = Path(temporary) / 'export'
        candidate = staged / 'layoutlmv3-with-amount-recovery-lir.json'
        write_json(candidate, predictions)
        write_json(staged / 'summary.json', {
            'scope': 'fitting-smoke' if smoke else 'official-test-follow-up',
            'documents': len(ids), 'archive_sha256': prior_summary['archive_sha256'],
            'original_predictions_sha256': prior['predictions_sha256'],
            'checkpoint_sha256': settings['checkpoint_sha256'],
            'model_lock_sha256': prior_summary['model_lock_sha256'],
            'scored_field_scope': LINE_ITEM_LABELS, 'statuses': dict(statuses),
            'reproduced_original_predictions': len(ids), 'changes': dict(changes),
            'prediction_sha256': sha256_file(candidate),
            'recovery_sources_sha256': recovery_hashes,
            'run_seconds': round(perf_counter() - started, 3),
        })
        staged.rename(output)
    print(f'Original predictions reproduced for {len(ids)} invoices. Changes: {dict(changes)}.')
    print(f'Private prediction file: {(output / candidate.name).relative_to(ROOT)}')


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--previous-run', type=Path, required=True)
    parser.add_argument('--smoke', action='store_true', help='Replay the original two fitting smoke invoices.')
    args = parser.parse_args()
    try:
        run(args.previous_run, args.smoke)
    except (KeyError, OSError, ValueError) as error:
        parser.exit(1, f'Local follow-up export failed ({type(error).__name__}): {error}\n')
