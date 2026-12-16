"""Diagnose line-item errors in the saved 600-update DocILE tuning predictions."""
from collections import Counter
from hashlib import sha256
from importlib.metadata import version
import json
from zipfile import ZipFile

from docile.dataset import CachingConfig, Dataset, Field
from docile.evaluation.line_item_matching import get_lir_matches
from docile.evaluation.pcc import get_document_pccs
from docile.evaluation.pcc_field_matching import get_matches

from contracts.docile_adapter import to_docile
from research.data.prepare_docile_pilot import ROOT, write_json
from research.data.shared_ocr import decode_ocr
from research.evaluation.score_development import LABELS, SCORER_VERSION, normalize_text
from research.model.train_invoice_model import ARCHIVE, sha256_file


STUDY = ROOT / '.local-runs/layoutlmv3-checkpoint-study'
LIR_LABELS = LABELS['LIR']


def read(path):
    return json.loads(path.read_bytes())


def ocr_evidence(field, words):
    text = normalize_text(field.fieldtype, field.text)
    if not text:
        return 'no_annotation_text'
    inside = []
    for word in words:
        left, top, right, bottom = word.bbox
        x, y = (left + right) / 2, (top + bottom) / 2
        if field.bbox.left <= x <= field.bbox.right and field.bbox.top <= y <= field.bbox.bottom:
            inside.append(word.text)
    observed = normalize_text(field.fieldtype, ' '.join(inside))
    if observed == text:
        return 'ocr_exact_text'
    if observed:
        return 'ocr_different_text'
    return 'no_ocr_word_center'


def audit_document(document, predictions, gold, ocr):
    pccs = get_document_pccs(document)
    strict, _ = get_lir_matches(predictions, gold, pccs)
    active = [field for field in predictions if not field.use_only_for_ap]
    no_rows = get_matches(active, gold, pccs)
    relaxed = get_matches(active, gold, pccs, iou_threshold=0.5)
    counts = {label: Counter() for label in LIR_LABELS}
    for label in LIR_LABELS:
        with_rows = strict.filter(fieldtype=label, exclude_only_for_ap=True)
        without_rows = no_rows.filter(fieldtype=label)
        data = counts[label]
        data.update(TP=len(with_rows.matches), FP=len(with_rows.false_positives),
                    FN=len(with_rows.false_negatives), TP_without_rows=len(without_rows.matches),
                    TP_without_rows_at_half_overlap=len(relaxed.filter(fieldtype=label).matches))
        for pair in with_rows.matches:
            expected = normalize_text(label, pair.gold.text)
            if expected:
                data['matched_with_annotation_text'] += 1
                data['matched_exact_text'] += normalize_text(label, pair.pred.text) == expected
        for field in without_rows.false_negatives:
            data[ocr_evidence(field, ocr.pages[field.page])] += 1

    for field in no_rows.false_positives:
        region = pccs.get_covered_pccs(field.bbox, field.page)
        labels_at_location = {
            candidate.fieldtype for candidate in gold
            if region and candidate.page == field.page and candidate.bbox.intersects(field.bbox)
            and region == pccs.get_covered_pccs(candidate.bbox, candidate.page)
        }
        if field.fieldtype in labels_at_location:
            counts[field.fieldtype]['extra_at_same_label_location'] += 1
        elif labels_at_location:
            counts[field.fieldtype]['extra_at_other_label_location'] += 1
        else:
            counts[field.fieldtype]['extra_elsewhere_or_partial_overlap'] += 1
    return counts


def saved_tuning_run():
    lock = read(STUDY / 'candidate-600.json')
    evidence = lock['score_reports']['600']
    score_path = ROOT / evidence['source']
    score = read(score_path)
    window = score_path.parent
    summary_path = window / 'summary.json'
    summary = read(summary_path)
    ids = summary['source_document_ids']
    if (version('docile-benchmark') != SCORER_VERSION or score['updates'] != 600
            or score['workload']['split'] != 'tuning' or score['workload']['smoke']
            or score['workload']['cutoffs']['LIR'] != 0 or len(ids) != len(set(ids))
            or len(ids) != score['workload']['documents']
            or sha256('\n'.join(ids).encode()).hexdigest() != score['workload']['ids_sha256']
            or sha256_file(score_path) != evidence['sha256']
            or sha256_file(summary_path) != score['window_summary_sha256']):
        raise ValueError('Expected the saved full tuning run for the selected 600-update checkpoint.')
    return evidence, score, window, ids


def run():
    evidence, score, window, ids = saved_tuning_run()
    documents = Dataset('checkpoint-audit', ARCHIVE, docids=ids, load_annotations=False,
                        load_ocr=False, cache_images=CachingConfig.OFF)
    by_field = {label: Counter() for label in LIR_LABELS}
    details = []
    with ZipFile(ARCHIVE) as archive:
        for index, document in enumerate(documents, 1):
            with document:
                gold = [field for field in document.annotation.li_fields if field.fieldtype in LIR_LABELS]
                if gold:
                    record = read(window / 'extractions' / f'{document.docid}.json')
                    fields = to_docile(record, 'LIR')[document.docid]
                    predictions = [Field.from_dict(field) for field in fields if field['fieldtype'] in LIR_LABELS]
                    ocr = decode_ocr(archive.read(f'ocr/{document.docid}.json'))
                    if ocr.input_sha256 != record['method']['ocr']['input_sha256']:
                        raise ValueError('Saved prediction and OCR inputs differ.')
                    counts = audit_document(document, predictions, gold, ocr)
                    for label, data in counts.items():
                        by_field[label].update(data)
                    details.append({'document_id': document.docid, 'pages': document.annotation.page_count,
                                    'by_field': counts})
            if index % 50 == 0 or index == len(ids):
                print(f'Audited {index}/{len(ids)} tuning invoices.', flush=True)

    expected = score['tasks']['LIR']
    total = Counter()
    for label, data in by_field.items():
        if any(data[key] != expected['by_field'][label][key] for key in ('TP', 'FP', 'FN')):
            raise ValueError(f'Strict counts differ from the saved score for {label}.')
        total.update(data)
    if len(details) != expected['documents']:
        raise ValueError('Audit and saved score eligibility differ.')
    report = {'source': evidence, 'documents': len(details), 'total': total,
              'by_field': by_field, 'by_document': details}
    output = STUDY / 'audit-600-tuning.json'
    write_json(output, report)
    print(json.dumps(total, indent=2))
    print(f'Private audit: {output.relative_to(ROOT)}')


if __name__ == '__main__':
    run()
