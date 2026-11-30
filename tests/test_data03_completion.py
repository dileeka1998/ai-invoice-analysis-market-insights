"""Research-contract boundaries, using fictional records and no model outputs."""
from copy import deepcopy
from pathlib import Path
import unittest

from contracts.docile_adapter import to_docile
from contracts.validate import ContractError, load_json, validate_extraction, validate_review


EXAMPLES = Path(__file__).resolve().parents[1] / 'contracts/examples'


def use_method(record, name):
    record['method']['name'] = name
    record['method']['rules_revision'] = 'fictional-rules' if name == 'ocr_rules' else None
    record['method']['model_revision'] = 'fictional-model' if name == 'layoutlmv3' else None
    return record


def correction(record, field_id, update):
    before = next(field for field in record['current_values'] if field['field_id'] == field_id)
    after = deepcopy(before)
    update(after)
    event = {
        'event_id': 'fictional-change', 'actor_id': 'fictional-reviewer',
        'occurred_at': '2026-11-26T10:02:00Z', 'from_revision': 0, 'to_revision': 1,
        'type': 'correct', 'changes': [{'field_id': field_id, 'before': deepcopy(before), 'after': after}],
    }
    record['history'] = [event]
    record['current_values'] = [after if field['field_id'] == field_id else field
                                for field in record['current_values']]
    record.update(revision=1, status='corrected')


def two_repeated_rows(record):
    first = record['predictions']['line_items'][0]
    second = deepcopy(first)
    second['line_item_id'] = 1
    for field in second['fields']:
        field['field_id'] += '-row-2'
        box = field['source']['bbox']
        field['source']['bbox'] = [box[0], box[1] + .3, box[2], box[3] + .3]
    record['predictions']['line_items'].append(second)
    return record


class Data03CompletionTests(unittest.TestCase):
    def setUp(self):
        self.raw = load_json(EXAMPLES / 'extraction.rules.completed.json')
        self.initial = load_json(EXAMPLES / 'review.extracted.json')

    def test_unrelated_existing_prediction_cannot_replace_field_provenance(self):
        validate_review(self.initial, self.raw)
        correction(self.initial, 'h-id', lambda field: field.update(source_prediction_ids=['h-vendor']))
        with self.assertRaisesRegex(ContractError, 'originating prediction reference'):
            validate_review(self.initial, self.raw)

    def test_originating_prediction_reference_cannot_be_cleared(self):
        correction(self.initial, 'h-id', lambda field: field.update(source_prediction_ids=[]))
        with self.assertRaisesRegex(ContractError, 'originating prediction reference'):
            validate_review(self.initial, self.raw)

    def test_manual_addition_cannot_claim_an_existing_prediction(self):
        added = deepcopy(self.initial['current_values'][0])
        added['field_id'] = 'manual-supplier'
        self.initial['history'] = [{
            'event_id': 'fictional-add', 'actor_id': 'fictional-reviewer',
            'occurred_at': '2026-11-26T10:02:00Z', 'from_revision': 0, 'to_revision': 1,
            'type': 'correct', 'changes': [{'field_id': added['field_id'], 'before': None, 'after': added}],
        }]
        self.initial['current_values'].append(added)
        self.initial.update(revision=1, status='corrected')
        with self.assertRaisesRegex(ContractError, 'Manual review fields cannot claim raw prediction references'):
            validate_review(self.initial, self.raw)

    def test_audited_relabelling_row_and_location_correction_remain_valid(self):
        raw_before = deepcopy(self.raw)

        def relabel(field):
            field['fieldtype'] = 'line_item_units_of_measure'
            field['line_item_id'] = 7
            field['sources'] = [{'page_index': 0, 'bbox': [.2, .4, .7, .45]}]

        correction(self.initial, 'li-description', relabel)
        validate_review(self.initial, self.raw)
        self.assertEqual(self.raw, raw_before)

    def test_terminal_document_cannot_have_pending_pages_for_either_method(self):
        for method in ['ocr_rules', 'layoutlmv3']:
            for status in ['failed', 'unsupported']:
                with self.subTest(method=method, status=status):
                    raw = use_method(load_json(EXAMPLES / f'extraction.{status}.json'), method)
                    raw['document'].update(page_count=1, pages=[{'page_index': 0, 'status': 'pending'}])
                    with self.assertRaisesRegex(ContractError, 'Terminal extraction cannot contain pending pages'):
                        validate_extraction(raw)

    def test_failed_document_can_record_pages_never_attempted(self):
        for method in ['ocr_rules', 'layoutlmv3']:
            with self.subTest(method=method):
                raw = use_method(load_json(EXAMPLES / 'extraction.failed.json'), method)
                raw['document']['page_count'] = 2
                raw['document']['pages'].append({'page_index': 1, 'status': 'failed'})
                raw['processing']['errors'].append({
                    'code': 'PAGE_NOT_ATTEMPTED', 'message': 'Stopped after the earlier page failed.', 'page_index': 1,
                })
                validate_extraction(raw)
                self.assertEqual(to_docile(raw, 'LIR'), {raw['document']['document_id']: []})

    def test_never_attempted_error_must_identify_a_failed_page(self):
        for page_index in [None, 0]:
            with self.subTest(page_index=page_index):
                raw = load_json(EXAMPLES / 'extraction.partial.json')
                raw['processing']['errors'].append({
                    'code': 'PAGE_NOT_ATTEMPTED', 'message': 'No attempt made.', 'page_index': page_index,
                })
                with self.assertRaisesRegex(ContractError, 'PAGE_NOT_ATTEMPTED must be an error identifying a failed page'):
                    validate_extraction(raw)

    def test_never_attempted_status_cannot_be_only_a_warning(self):
        raw = load_json(EXAMPLES / 'extraction.partial.json')
        raw['processing']['warnings'].append({
            'code': 'PAGE_NOT_ATTEMPTED', 'message': 'No attempt made.', 'page_index': 1,
        })
        with self.assertRaisesRegex(ContractError, 'PAGE_NOT_ATTEMPTED must be an error identifying a failed page'):
            validate_extraction(raw)

    def test_unsupported_document_has_only_unsupported_pages_when_known(self):
        raw = load_json(EXAMPLES / 'extraction.unsupported.json')
        raw['document'].update(page_count=1, pages=[{'page_index': 0, 'status': 'failed'}])
        with self.assertRaisesRegex(ContractError, 'Unsupported extraction needs unsupported page states'):
            validate_extraction(raw)

    def test_valid_terminal_states_export_equivalent_results_for_both_methods(self):
        for method in ['ocr_rules', 'layoutlmv3']:
            for state in ['completed', 'partial', 'failed', 'unsupported']:
                with self.subTest(method=method, state=state):
                    filename = 'extraction.rules.completed.json' if state == 'completed' else f'extraction.{state}.json'
                    raw = use_method(load_json(EXAMPLES / filename), method)
                    validate_extraction(raw)
                    predictions = to_docile(raw, 'LIR')
                    self.assertIn(raw['document']['document_id'], predictions)

    def test_partial_cannot_contain_an_unfinished_page(self):
        raw = load_json(EXAMPLES / 'extraction.partial.json')
        raw['document']['page_count'] = 3
        raw['document']['pages'].append({'page_index': 2, 'status': 'pending'})
        with self.assertRaisesRegex(ContractError, 'Partial is terminal'):
            validate_extraction(raw)

    def test_nonterminal_results_cannot_be_exported_as_final_predictions(self):
        for status in ['queued', 'processing']:
            with self.subTest(status=status):
                raw = load_json(EXAMPLES / 'extraction.queued.json')
                raw['processing']['status'] = status
                validate_extraction(raw)
                with self.assertRaisesRegex(ContractError, 'Only terminal extraction results can be exported'):
                    to_docile(raw, 'LIR')

    def test_repeated_values_keep_separate_field_occurrences_and_rows(self):
        for method in ['ocr_rules', 'layoutlmv3']:
            with self.subTest(method=method):
                raw = use_method(two_repeated_rows(deepcopy(self.raw)), method)
                validate_extraction(raw)
                exported = to_docile(raw, 'LIR')[raw['document']['document_id']]
                self.assertEqual(len(exported), 10)
                self.assertEqual([field['line_item_id'] for field in exported], [0] * 5 + [1] * 5)
                self.assertEqual(exported[0]['text'], exported[5]['text'])
                self.assertNotEqual(exported[0]['bbox'], exported[5]['bbox'])

    def test_wrong_row_association_is_preserved_for_official_lir_matching(self):
        raw = two_repeated_rows(deepcopy(self.raw))
        correct = to_docile(raw, 'LIR')[raw['document']['document_id']]
        first, second = raw['predictions']['line_items']
        first['fields'][1], second['fields'][1] = second['fields'][1], first['fields'][1]
        wrong = to_docile(raw, 'LIR')[raw['document']['document_id']]

        def by_location(fields):
            return {(field['fieldtype'], tuple(field['bbox'])): field for field in fields}

        before, after = by_location(correct), by_location(wrong)
        self.assertEqual(set(before), set(after))  # Same detected fields and locations.
        changed = [key for key in before if before[key]['line_item_id'] != after[key]['line_item_id']]
        self.assertEqual(len(changed), 2)  # The row errors are not erased by flattening.

    def test_human_correction_does_not_change_raw_benchmark_export(self):
        before = to_docile(self.raw, 'KILE')
        corrected = load_json(EXAMPLES / 'review.corrected.json')
        validate_review(corrected, self.raw)
        self.assertEqual(to_docile(self.raw, 'KILE'), before)
        with self.assertRaises(ContractError):
            to_docile(corrected, 'KILE')

    def test_adapter_emits_integer_page_and_row_identifiers(self):
        self.raw['predictions']['line_items'][0]['line_item_id'] = 0.0
        for field in self.raw['predictions']['line_items'][0]['fields']:
            field['source']['page_index'] = 0.0
        exported = to_docile(self.raw, 'LIR')[self.raw['document']['document_id']]
        self.assertTrue(all(type(field['page']) is int and type(field['line_item_id']) is int
                            for field in exported))


if __name__ == '__main__':
    unittest.main()
