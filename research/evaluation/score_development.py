"""Score the development baseline using the pinned DocILE matchers."""
from __future__ import annotations

from collections import Counter
from importlib.metadata import version
import unicodedata

from docile.dataset import Field
from docile.evaluation.evaluate import compute_metrics
from docile.evaluation.line_item_matching import get_lir_matches
from docile.evaluation.pcc import get_document_pccs
from docile.evaluation.pcc_field_matching import get_matches

from contracts.docile_adapter import to_docile
from research.baseline.header_rules import HEADER_LABELS
from research.baseline.line_item_rules import LINE_ITEM_LABELS
from research.evaluation.check_docile_scorer import SCORER_VERSION

LABELS = {'KILE': HEADER_LABELS, 'LIR': LINE_ITEM_LABELS}


def metrics_with_support(matchings):
    metrics = compute_metrics(matchings)
    if not (metrics['TP'] or metrics['FN']):
        return {**metrics, 'AP': None, 'f1': None, 'precision': None, 'recall': None}
    return metrics


def normalize_text(label: str, text: str | None) -> str:
    normalized = ' '.join(unicodedata.normalize('NFC', text or '').split())
    if label in ('vendor_name', 'line_item_description'):
        return normalized.casefold()
    if label == 'currency_code_amount_due':
        return normalized.upper()
    return normalized


def text_metrics(matchings, labels):
    results = {}
    for label in labels:
        paired, all_gold, correct = 0, 0, 0
        for matching in matchings.values():
            all_gold += sum(bool(normalize_text(label, gold.text)) for gold in matching.annotations
                            if gold.fieldtype == label)
            for pair in matching.matches:
                if pair.gold.fieldtype != label:
                    continue
                gold = normalize_text(label, pair.gold.text)
                if gold:
                    paired += 1
                    correct += normalize_text(label, pair.pred.text) == gold
        results[label] = {
            'correct': correct, 'matched_values': paired, 'gold_values': all_gold,
            'matched_accuracy': correct / paired if paired else None,
            'end_to_end_coverage': correct / all_gold if all_gold else None,
        }
    return results


class DevelopmentScorer:
    def __init__(self):
        if version('docile-benchmark') != SCORER_VERSION:
            raise ValueError(f'Expected DocILE scorer {SCORER_VERSION}.')
        self.matchings = {'KILE': {}, 'LIR': {}}
        self.lir_diagnostics = Counter()
        self.examples = {}

    def add(self, extraction, document):
        if extraction['document']['document_id'] != document.docid:
            raise ValueError('Scorer document and extraction document differ.')
        with document:
            if extraction['document']['page_count'] != document.annotation.page_count:
                raise ValueError('Annotation and OCR page counts differ.')
            if any(
                'snapped_geometry' not in word
                for page in document.ocr.content['pages'] for block in page['blocks']
                for line in block['lines'] for word in line['words']
            ):
                raise ValueError('The official scoring OCR cache needs snapped word boxes.')
            annotations = {
                'KILE': [field for field in document.annotation.fields if field.fieldtype in HEADER_LABELS],
                'LIR': [field for field in document.annotation.li_fields if field.fieldtype in LINE_ITEM_LABELS],
            }
            pccs = get_document_pccs(document)
        for task in LABELS:
            gold = annotations[task]
            if task == 'LIR' and not gold:
                continue
            fields = to_docile(extraction, task)[document.docid]
            predictions = [Field.from_dict(field) for field in fields if field['fieldtype'] in LABELS[task]]
            if task == 'LIR':
                matching, _ = get_lir_matches(predictions, gold, pccs, iou_threshold=1.0)
                without_rows = get_matches(predictions, gold, pccs, iou_threshold=1.0)
                for category, observed in [
                    ('no_predicted_line_items', not predictions),
                    ('fewer_matches_with_row_constraint', len(without_rows.matches) > len(matching.matches)),
                    ('unmatched_fields', bool(matching.false_positives or matching.false_negatives)),
                ]:
                    if observed:
                        self.lir_diagnostics[category] += 1
                        if category not in self.examples:
                            self.examples[category] = {
                                'document_id': document.docid,
                                'row_agnostic_matches': len(without_rows.matches),
                                'row_aware_matching': matching.to_dict(),
                            }
            else:
                matching = get_matches(predictions, gold, pccs, iou_threshold=1.0)
            self.matchings[task][document.docid] = matching

    def report(self):
        report = {'scorer_version': SCORER_VERSION, 'tasks': {}, 'lir_error_documents': dict(self.lir_diagnostics)}
        per_document = {}
        for task, matches in self.matchings.items():
            report['tasks'][task] = {
                'documents': len(matches), 'labels': LABELS[task], 'metrics': metrics_with_support(matches),
                'by_field': {
                    label: metrics_with_support({doc: matching.filter(fieldtype=label) for doc, matching in matches.items()})
                    for label in LABELS[task]
                },
                'text_values': text_metrics(matches, LABELS[task]),
            }
            per_document[task] = {
                doc: {'TP': len(matching.matches), 'FP': len(matching.false_positives), 'FN': len(matching.false_negatives)}
                for doc, matching in matches.items()
            }
        report['lir_documents_excluded_without_selected_gold'] = len(self.matchings['KILE']) - len(self.matchings['LIR'])
        return report, per_document, self.examples
