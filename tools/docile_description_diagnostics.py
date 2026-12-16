"""Trace missed descriptions in a saved, full DocILE validation run."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
import unicodedata
from zipfile import ZipFile

from docile.dataset import CachingConfig, Dataset, Field
from docile.evaluation.line_item_matching import get_lir_matches
from docile.evaluation.pcc import get_document_pccs
from docile.evaluation.pcc_field_matching import get_matches

from research.data.prepare_docile_pilot import write_json
from research.model.train_invoice_model import ARCHIVE, sha256_file
from tools.docile_organizer_finetune import DESCRIPTION
from tools.docile_validation_row_study import validation_ids


OCR_RECALL_CUTOFF = .8
PCC_NEAR_OVERLAP = .5
PCC_TIGHT_FRACTION = .85
PCC_FRAGMENT_COVERAGE = .9


def normalized_words(text):
    return Counter(re.findall(r'[^\W_]+', unicodedata.normalize('NFKC', text or '').casefold()))


def ocr_evidence(gold, words):
    relevant = [word for word in words
                if word.text and word.bbox.area > 0
                and word.bbox.intersection(gold.bbox).area >= .5 * word.bbox.area]
    text = ' '.join(word.text for word in relevant)
    expected = normalized_words(gold.text)
    if not expected:
        return 'annotation_text_unavailable', None, text
    recall = (expected & normalized_words(text)).total() / expected.total()
    if not relevant:
        return 'no_ocr_words', recall, text
    quality = 'high_word_recall' if recall >= OCR_RECALL_CUTOFF else 'low_word_recall'
    return quality, recall, text


def box_evidence(gold_pccs, candidates, exact_without_rows):
    overlaps = [(field, centers, centers & gold_pccs) for field, centers in candidates
                if centers & gold_pccs]
    if not overlaps:
        reason = 'exact_without_row_assignment' if exact_without_rows else 'no_pcc_overlap'
        return reason, None, 0.0, None, None
    best, best_centers, common = max(overlaps, key=lambda item: len(item[2]) / len(item[1] | gold_pccs))
    iou = len(common) / len(best_centers | gold_pccs)
    coverage = len(common) / len(gold_pccs)
    precision = len(common) / len(best_centers)
    fragments = [shared for _, centers, shared in overlaps
                 if len(shared) / len(centers) >= PCC_TIGHT_FRACTION]
    if exact_without_rows:
        reason = 'exact_without_row_assignment'
    elif (len(fragments) > 1 and max(map(len, fragments)) < PCC_FRAGMENT_COVERAGE * len(gold_pccs)
          and len(set().union(*fragments)) >= PCC_FRAGMENT_COVERAGE * len(gold_pccs)):
        reason = 'multiple_fragments_cover_description'
    elif iou < PCC_NEAR_OVERLAP:
        reason = 'weak_pcc_overlap'
    elif coverage < PCC_FRAGMENT_COVERAGE and precision >= PCC_TIGHT_FRACTION:
        reason = 'near_match_cuts_description_short'
    elif coverage >= PCC_FRAGMENT_COVERAGE and precision < PCC_TIGHT_FRACTION:
        reason = 'near_match_includes_extra_text'
    else:
        reason = 'other_near_match'
    return reason, best, iou, coverage, precision


def diagnose(run, output):
    if output.exists():
        raise ValueError('Choose a new diagnostics report path.')
    path = run / 'val_predictions_LIR.json'
    raw_predictions = json.loads(path.read_bytes())
    comparison = json.loads((run / 'comparison.json').read_bytes())
    with ZipFile(ARCHIVE) as archive:
        ids = validation_ids(archive)
    if set(ids) != raw_predictions.keys() or comparison['documents'] != len(ids):
        raise ValueError('The report requires a completed prediction run on all 500 validation invoices.')
    dataset = Dataset('description-diagnostics', ARCHIVE, docids=ids, load_annotations=False,
                      load_ocr=False, cache_images=CachingConfig.OFF)
    counts = Counter(tp=0, fp=0, fn=0)
    by_ocr_and_geometry = defaultdict(Counter)
    no_overlap_by_ocr_and_row = defaultdict(Counter)
    examples = defaultdict(list)
    for index, document in enumerate(dataset, 1):
        predictions = [Field.from_dict({k: v for k, v in raw.items() if k != 'groups'})
                       for raw in raw_predictions[document.docid]]
        with document:
            gold = document.annotation.li_fields
            pcc = get_document_pccs(document)
            matching, _ = get_lir_matches(predictions, gold, pcc)
            descriptions = matching.filter(exclude_only_for_ap=True, fieldtype=DESCRIPTION)
            counts.update(tp=len(descriptions.matches), fp=len(descriptions.false_positives),
                          fn=len(descriptions.false_negatives))
            if descriptions.false_negatives:
                matched_rows = {pair.gold.line_item_id
                                for pair in matching.filter(exclude_only_for_ap=True).matches}
                localized = get_matches(descriptions.predictions, descriptions.annotations, pcc)
                exact = {id(pair.gold) for pair in localized.matches}
                candidates = defaultdict(list)
                for pred in descriptions.predictions:
                    candidates[pred.page].append((pred, pcc.get_covered_pccs(pred.bbox, pred.page)))
                for page in sorted({field.page for field in descriptions.false_negatives}):
                    words = document.ocr.get_all_words(page=page, snapped=True)
                    for missed in (field for field in descriptions.false_negatives if field.page == page):
                        quality, recall, ocr_text = ocr_evidence(missed, words)
                        centers = pcc.get_covered_pccs(missed.bbox, page)
                        reason, best, overlap, coverage, precision = box_evidence(
                            centers, candidates[page], id(missed) in exact
                        )
                        by_ocr_and_geometry[quality][reason] += 1
                        row_matched = missed.line_item_id in matched_rows
                        if reason == 'no_pcc_overlap':
                            no_overlap_by_ocr_and_row[quality]['row_matched' if row_matched else 'row_unmatched'] += 1
                        if len(examples[reason]) < 3:
                            examples[reason].append({
                                'document_id': document.docid, 'page': page + 1,
                                'gold_row': missed.line_item_id, 'gold_text': missed.text,
                                'gold_bbox': missed.bbox.to_tuple(),
                                'gold_row_matched': row_matched,
                                'ocr_text': ocr_text, 'ocr_word_recall': recall,
                                'prediction_text': best.text if best else None,
                                'prediction_row': best.line_item_id if best else None,
                                'best_pcc_iou': overlap, 'best_pcc_recall': coverage,
                                'best_pcc_precision': precision,
                            })
        if index % 100 == 0:
            print(f'Traced {index}/{len(ids)} validation invoices.', flush=True)
    baseline = comparison.get('descriptions', {}).get('inferred')
    if baseline and any(counts[key] != baseline[key.upper()] for key in counts):
        raise ValueError('Recomputed description matching differs from the saved run.')
    report = {
        'scope': 'inspected DocILE validation, all LIR labels used for row matching',
        'documents': len(ids),
        'checkpoint_sha256': comparison['checkpoint_sha256'],
        'prediction_sha256': sha256_file(path),
        'description_counts': counts,
        'thresholds': {'ocr_word_recall': OCR_RECALL_CUTOFF, 'near_pcc_iou': PCC_NEAR_OVERLAP,
                       'pcc_precision': PCC_TIGHT_FRACTION, 'pcc_recall': PCC_FRAGMENT_COVERAGE},
        'misses_by_ocr_and_geometry': by_ocr_and_geometry,
        'no_overlap_by_ocr_and_row_match': no_overlap_by_ocr_and_row,
        'examples': examples,
    }
    write_json(output, report)
    print(json.dumps({k: v for k, v in report.items() if k != 'examples'}, indent=2))
    print(f'Description diagnostics: {output}')


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--run', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    diagnose(args.run, args.output)
