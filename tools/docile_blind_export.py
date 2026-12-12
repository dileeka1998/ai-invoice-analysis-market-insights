"""Generate paired local LIR prediction files for DocILE's official blind test."""
import argparse
from collections import Counter
import json
from tempfile import TemporaryDirectory
from time import perf_counter
from uuid import uuid4
from zipfile import ZipFile

from contracts.docile_adapter import to_docile
from research.baseline.header_rules import extract_headers
from research.baseline.line_item_rules import extract_line_items
from research.data.audit_docile_splits import read_ids
from research.data.invoice_labels import LINE_ITEM_LABELS
from research.data.prepare_docile_pilot import write_json
from research.evaluation.eval02_worker import attempt, predict_model
from research.evaluation.prediction_policy import evaluation_view
from research.model.train_invoice_model import ARCHIVE, processors, sha256_file

from .layoutlmv3_retrospective import LOCK, ROOT, STUDY, checked_settings


TEST_ARCHIVE = ARCHIVE.with_name('test.zip')


def test_ids(test, original):
    ids = read_ids(test.read('test.json'), 'official test IDs')
    prior = read_ids(original.read('train.json'), 'released train IDs') | read_ids(
        original.read('val.json'), 'released validation IDs',
    )
    if len(ids) != 1000 or ids & prior:
        raise ValueError('Expected 1,000 official test IDs disjoint from the local train/validation release.')
    for docid in ids:
        for member in (f'pdfs/{docid}.pdf', f'ocr/{docid}.json'):
            if not test.getinfo(member).file_size:
                raise ValueError('An official test PDF or cached OCR member is empty.')
    return sorted(ids)


def rules_prediction(_pdf, ocr):
    return {'header_fields': extract_headers(ocr), 'line_items': extract_line_items(ocr)}, [], [
        'completed',
    ] * len(ocr.pages)


def model_prediction(settings, threads):
    import torch

    from research.model.layoutlmv3_invoice import InvoiceLayoutLMv3

    torch.set_num_threads(threads)
    torch.set_num_interop_threads(1)
    tokenizer, processor = processors()
    model = InvoiceLayoutLMv3.from_finetuned_weights(ROOT / settings['checkpoint']).eval()

    def predict(pdf, ocr):
        return predict_model(pdf, ocr, model, tokenizer, processor, settings['overlap'])

    return predict


def export_method(archive, ids, run_id, method, settings, threads):
    predict = rules_prediction if method == 'rules' else model_prediction(settings, threads)
    rows, statuses = {}, Counter()
    started = perf_counter()
    for index, docid in enumerate(ids, 1):
        result = attempt(archive, method, settings, predict, {'docid': docid, 'run_id': f'{run_id}-{method}-{index}'},
                         lambda _metrics: None)
        record = json.loads(result['record_json'])
        statuses[record['processing']['status']] += 1
        view = evaluation_view(record, settings['cutoffs']['KILE'], settings['cutoffs']['LIR'])
        fields = to_docile(view, 'LIR')[docid]
        # The official main metric scores localization. Omit text from the submission files.
        rows[docid] = [{key: value for key, value in field.items() if key != 'text'}
                       for field in fields if field['fieldtype'] in LINE_ITEM_LABELS]
        if index % 25 == 0 or index == len(ids):
            print(f'{method}: {index}/{len(ids)} exports', flush=True)
    return rows, {'statuses': dict(statuses), 'run_seconds': round(perf_counter() - started, 3)}


def run(smoke):
    manifest, lock = checked_settings('inference')
    source = ARCHIVE if smoke else TEST_ARCHIVE
    if not source.is_file():
        raise ValueError('The private official test archive is missing. Download test.zip first.')
    STUDY.mkdir(parents=True, exist_ok=True)
    scope = 'fitting-smoke' if smoke else 'official-test'
    run_id = f'blind-{scope}-{uuid4().hex}'
    output = STUDY / run_id
    with ZipFile(source) as archive, ZipFile(ARCHIVE) as original, TemporaryDirectory(dir=STUDY) as tmp:
        ids = manifest['warmup_order'][:2] if smoke else test_ids(archive, original)
        staged = ROOT / tmp / 'exports'
        summary = {'scope': scope, 'documents': len(ids), 'archive_sha256': sha256_file(source),
                   'model_lock_sha256': sha256_file(LOCK), 'scored_field_scope': LINE_ITEM_LABELS, 'methods': {}}
        for method, settings in lock['methods'].items():
            rows, status = export_method(archive, ids, run_id, method, settings, manifest['resource_budget']['threads'])
            file = staged / f'{method}-lir.json'
            write_json(file, rows)
            summary['methods'][method] = {**status, 'predictions_sha256': sha256_file(file)}
        write_json(staged / 'summary.json', summary)
        staged.rename(output)
    print(f'Private prediction files: {output.relative_to(ROOT)}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--smoke', action='store_true', help='Verify export on two fitting invoices.')
    args = parser.parse_args()
    try:
        run(args.smoke)
    except (KeyError, OSError, ValueError) as error:
        parser.exit(1, f'Local export failed ({type(error).__name__}): {error}\n')
