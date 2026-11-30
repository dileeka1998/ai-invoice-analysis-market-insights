"""Fictional contract checks; no dataset files, model weights or network calls."""
from copy import deepcopy
from pathlib import Path
import json
import tempfile
import unittest
from unittest.mock import patch
import contextlib
import io

from contracts.validate import (ContractError, check_examples, load_json, validate_extraction,
                                validate_review, validate_review_update, validators)
from contracts.docile_adapter import to_docile

EXAMPLES=Path(__file__).resolve().parents[1]/'contracts/examples'


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.raw=load_json(EXAMPLES/'extraction.rules.completed.json')
        self.initial=load_json(EXAMPLES/'review.extracted.json')
        self.corrected=load_json(EXAMPLES/'review.corrected.json')
        self.verified=load_json(EXAMPLES/'review.verified.json')
        self.reopened=load_json(EXAMPLES/'review.reopened.json')

    def rejected_raw(self, payload):
        with self.assertRaises(ContractError):validate_extraction(payload)

    def rejected_review(self, payload, extraction=None):
        with self.assertRaises(ContractError):validate_review(payload, extraction or self.raw)

    def test_all_schemas_are_valid(self):
        self.assertEqual(set(validators()),{'common','extraction','review'})

    def test_all_fictional_examples(self):
        self.assertEqual(check_examples(),11)

    def test_unknown_version(self):
        self.raw['schema_version']='99.0.0';self.rejected_raw(self.raw)

    def test_unknown_properties(self):
        self.raw['secret_debug_output']='not allowed';self.rejected_raw(self.raw)

    def test_invalid_timestamp(self):
        self.raw['created_at']='yesterday';self.rejected_raw(self.raw)

    def test_page_reference_out_of_range(self):
        self.raw['predictions']['header_fields'][0]['source']['page_index']=1;self.rejected_raw(self.raw)

    def test_missing_page_status(self):
        self.raw['document']['pages']=[];self.rejected_raw(self.raw)

    def test_duplicate_page_status(self):
        self.raw['document']['pages']*=2;self.rejected_raw(self.raw)

    def test_box_order_and_area(self):
        for box in [[.5,.1,.4,.3],[.1,.5,.3,.4],[.1,.1,.1,.3],[.1,.1,.3,.1]]:
            with self.subTest(box=box):
                raw=deepcopy(self.raw);raw['predictions']['header_fields'][0]['source']['bbox']=box;self.rejected_raw(raw)

    def test_box_out_of_normalised_range(self):
        self.raw['predictions']['header_fields'][0]['source']['bbox']=[-.1,.1,1.1,.2];self.rejected_raw(self.raw)

    def test_duplicate_prediction_ids_across_containers(self):
        self.raw['predictions']['line_items'][0]['fields'][0]['field_id']='h-id';self.rejected_raw(self.raw)

    def test_duplicate_line_item_ids(self):
        second=deepcopy(self.raw['predictions']['line_items'][0])
        for f in second['fields']:f['field_id']+='-second'
        self.raw['predictions']['line_items'].append(second);self.rejected_raw(self.raw)

    def test_field_in_wrong_container(self):
        self.raw['predictions']['header_fields'][0]['fieldtype']='line_item_description';self.rejected_raw(self.raw)

    def test_missing_method_revision(self):
        self.raw['method']['rules_revision']=None;self.rejected_raw(self.raw)

    def test_confidence_is_not_assumed_available(self):
        validate_extraction(self.raw)
        self.raw['predictions']['header_fields'][0]['confidence']['value']=.9;self.rejected_raw(self.raw)

    def test_probability_range(self):
        self.raw['predictions']['header_fields'][0]['confidence']={'value':1.1,'score_type':'probability'};self.rejected_raw(self.raw)

    def test_logit_scores_need_not_be_probabilities(self):
        self.raw['predictions']['header_fields'][0]['confidence']={'value':-4.2,'score_type':'logit'};validate_extraction(self.raw)

    def test_nonfinite_numbers(self):
        self.raw['predictions']['header_fields'][0]['confidence']={'value':float('nan'),'score_type':'logit'};self.rejected_raw(self.raw)

    def test_completed_with_failed_page(self):
        self.raw['document']['pages'][0]['status']='failed';self.rejected_raw(self.raw)

    def test_completed_with_error(self):
        self.raw['processing']['errors']=[{'code':'FAILED','message':'Failure','page_index':None}];self.rejected_raw(self.raw)

    def test_completed_requires_fingerprints(self):
        self.raw['method']['ocr']['input_sha256']=None;self.rejected_raw(self.raw)

    def test_empty_completed_needs_warning(self):
        self.raw['predictions']={'header_fields':[],'line_items':[]};self.rejected_raw(self.raw)
        self.raw['processing']['warnings']=[{'code':'NO_FIELDS_FOUND','message':'No predictions','page_index':None}];validate_extraction(self.raw)

    def test_queued_cannot_expose_predictions(self):
        self.raw['processing']['status']='queued';self.rejected_raw(self.raw)

    def test_processing_progress(self):
        raw=load_json(EXAMPLES/'extraction.queued.json');raw['processing']['status']='processing';validate_extraction(raw)

    def test_partial_requires_failed_pages(self):
        self.raw['processing'].update(status='partial',errors=[{'code':'FAILED','message':'Failure','page_index':None}]);self.rejected_raw(self.raw)

    def test_prediction_on_failed_page(self):
        raw=load_json(EXAMPLES/'extraction.partial.json');raw['predictions']['header_fields'][0]['source']['page_index']=1;self.rejected_raw(raw)

    def test_failed_needs_structured_error(self):
        raw=load_json(EXAMPLES/'extraction.failed.json');raw['processing']['errors']=[];self.rejected_raw(raw)

    def test_image_cannot_be_multi_page(self):
        raw=load_json(EXAMPLES/'extraction.partial.json');raw['document']['media_type']='image/png';self.rejected_raw(raw)

    def test_review_binding(self):
        self.initial['extraction_run_id']='other-run';self.rejected_review(self.initial)

    def test_initial_review_cannot_drop_a_prediction(self):
        self.initial['initial_values'].pop();self.rejected_review(self.initial)

    def test_normalised_money_uses_decimal_strings(self):
        self.initial['initial_values'][4]['value']['value']=10000.0;self.rejected_review(self.initial)

    def test_normalised_field_kind(self):
        self.initial['initial_values'][4]['value']={'kind':'text','value':'10000'};self.rejected_review(self.initial)

    def test_invalid_calendar_date(self):
        self.initial['initial_values'][2]['value']['value']='2026-02-30';self.rejected_review(self.initial)

    def test_snapshot_tampering(self):
        self.corrected['current_values'][1]['value']['value']='unrecorded change';self.rejected_review(self.corrected)

    def test_correction_before_must_match(self):
        self.corrected['history'][0]['changes'][0]['before']['value']['value']='not previous';self.rejected_review(self.corrected)

    def test_revision_gaps(self):
        self.corrected['history'][0]['to_revision']=2;self.rejected_review(self.corrected)

    def test_event_chronology(self):
        self.verified['history'][1]['occurred_at']='2026-11-26T09:00:00Z';self.rejected_review(self.verified)

    def test_duplicate_events(self):
        self.verified['history'][1]['event_id']=self.verified['history'][0]['event_id'];self.rejected_review(self.verified)

    def test_edit_after_verify_requires_reopen(self):
        event=deepcopy(self.corrected['history'][0]);event.update(event_id='edit-again',from_revision=2,to_revision=3,occurred_at='2026-11-26T10:04:00Z')
        before=deepcopy(self.verified['current_values'][1]);after=deepcopy(before);after['value']['value']='another-id'
        event['changes']=[{'field_id':before['field_id'],'before':before,'after':after}]
        self.verified['history'].append(event);self.verified.update(revision=3,status='corrected');self.verified['current_values'][1]=after;self.rejected_review(self.verified)

    def test_reopen_is_append_only(self):
        validate_review_update(self.verified,self.reopened,self.raw)

    def test_reopen_before_verification_rejected(self):
        self.corrected['history'][0]={'event_id':'bad-reopen','actor_id':'demo-reviewer','occurred_at':'2026-11-26T10:02:00Z','from_revision':0,'to_revision':1,'type':'reopen','reason':'test'};self.rejected_review(self.corrected)

    def test_rewritten_history_rejected_even_if_snapshot_consistent(self):
        altered=deepcopy(self.reopened);altered['history'][0]['actor_id']='different-actor'
        validate_review(altered,self.raw)
        with self.assertRaises(ContractError):validate_review_update(self.verified,altered,self.raw)

    def test_unknown_source_prediction(self):
        after = self.corrected['history'][0]['changes'][0]['after']
        after['source_prediction_ids'] = ['unknown']
        self.corrected['current_values'][1] = deepcopy(after)

        with self.assertRaisesRegex(ContractError, 'Review references a nonexistent raw prediction'):
            validate_review(self.corrected, self.raw)

    def test_partial_cannot_be_verified(self):
        raw = load_json(EXAMPLES / 'extraction.partial.json')
        partial_review = deepcopy(self.corrected)
        partial_review['extraction_run_id'] = raw['run_id']
        validate_review(partial_review, raw)

        partial_review['history'].append(deepcopy(self.verified['history'][1]))
        partial_review.update(revision=2, status='verified')
        with self.assertRaisesRegex(ContractError, 'Partial, failed or unsupported processing cannot be verified'):
            validate_review(partial_review, raw)

    def test_verification_requires_money_currency(self):
        self.verified['initial_values'][4]['value']['currency']=None;self.verified['current_values'][4]['value']['currency']=None;self.rejected_review(self.verified)

    def test_schema_validation_does_not_prove_factual_accuracy(self):
        self.raw['predictions']['header_fields'][6]['text']='a structurally valid but potentially wrong prediction';validate_extraction(self.raw)

    def test_adapter_preserves_raw_fields_and_grouping(self):
        source=deepcopy(self.raw)
        fields=to_docile(self.raw,'LIR')[self.raw['document']['document_id']]
        self.assertEqual(len(fields),5);self.assertEqual(fields[0]['line_item_id'],0)
        self.assertEqual(fields[0]['bbox'],self.raw['predictions']['line_items'][0]['fields'][0]['source']['bbox'])
        self.assertEqual(source,self.raw)
        headers=to_docile(self.raw,'KILE')[self.raw['document']['document_id']]
        self.assertEqual(headers[1]['text'],'DEMO-001');self.assertNotIn('line_item_id',headers[1])

    def test_adapter_keeps_ap_flag_and_null_score(self):
        self.raw['predictions']['header_fields'][0]['use_only_for_ap']=True
        f=to_docile(self.raw,'KILE')[self.raw['document']['document_id']][0]
        self.assertTrue(f['use_only_for_ap']);self.assertIsNone(f['score'])

    def test_adapter_keeps_failed_document_with_empty_predictions(self):
        raw=load_json(EXAMPLES/'extraction.failed.json');self.assertEqual(to_docile(raw,'LIR'),{raw['document']['document_id']:[]})

    def test_adapter_rejects_review_record(self):
        with self.assertRaises(ContractError):to_docile(self.verified,'LIR')

    def test_duplicate_keys_and_invalid_json_numbers(self):
        for text in ['{"a":1,"a":2}','{"a":NaN}','{"a":Infinity}']:
            with self.subTest(text=text), tempfile.TemporaryDirectory() as directory:
                p=Path(directory)/'invalid.json';p.write_text(text)
                with self.assertRaises(ContractError):load_json(p)

    def test_manual_missing_field_can_be_added_with_source(self):
        record=deepcopy(self.initial)
        added={'field_id':'manual-due-date','fieldtype':'date_due','line_item_id':None,
               'value':{'kind':'date','value':'2026-12-26'},'source_prediction_ids':[],
               'sources':[{'page_index':0,'bbox':[.1,.9,.5,.95]}]}
        record['history']=[{'event_id':'manual-add','actor_id':'demo-reviewer','occurred_at':'2026-11-26T10:02:00Z',
                            'type':'correct','from_revision':0,'to_revision':1,
                            'changes':[{'field_id':added['field_id'],'before':None,'after':added}]}]
        record['current_values'].append(deepcopy(added));record.update(status='corrected',revision=1)
        validate_review_update(self.initial,record,self.raw)

    def test_false_positive_can_be_removed_without_erasing_raw_prediction(self):
        record=deepcopy(self.initial);before=record['current_values'].pop()
        record['history']=[{'event_id':'manual-remove','actor_id':'demo-reviewer','occurred_at':'2026-11-26T10:02:00Z',
                            'type':'correct','from_revision':0,'to_revision':1,
                            'changes':[{'field_id':before['field_id'],'before':before,'after':None}]}]
        record.update(status='corrected',revision=1)
        validate_review_update(self.initial,record,self.raw)
        self.assertEqual(len(record['initial_values']),13)
        self.assertEqual(len(record['current_values']),12)

    def test_reopened_record_can_be_corrected_and_verified_again(self):
        record=deepcopy(self.reopened);before=deepcopy(record['current_values'][1]);after=deepcopy(before);after['value']['value']='DEMO-001-RECHECKED'
        record['history'].extend([
            {'event_id':'recheck-edit','actor_id':'demo-reviewer','occurred_at':'2026-11-26T10:05:00Z',
             'type':'correct','from_revision':3,'to_revision':4,
             'changes':[{'field_id':before['field_id'],'before':before,'after':after}]},
            {'event_id':'recheck-verify','actor_id':'demo-reviewer','occurred_at':'2026-11-26T10:06:00Z',
             'type':'verify','from_revision':4,'to_revision':5}])
        record['current_values'][1]=after;record.update(status='verified',revision=5)
        validate_review_update(self.reopened,record,self.raw)

    def test_rfc3339_lowercase_timezone_is_accepted(self):
        self.raw['created_at']='2026-11-26t10:00:00z';validate_review(self.initial,self.raw)

    def test_cli_rejects_non_object_without_dumping_input(self):
        from contracts.validate import main
        with tempfile.TemporaryDirectory() as directory:
            p=Path(directory)/'invalid.json';p.write_text('["private-input"]');output=io.StringIO()
            with patch('sys.argv',['contracts.validate',str(p)]),contextlib.redirect_stderr(output):
                self.assertEqual(main(),1)
            self.assertNotIn('private-input',output.getvalue())


if __name__=='__main__':unittest.main()
