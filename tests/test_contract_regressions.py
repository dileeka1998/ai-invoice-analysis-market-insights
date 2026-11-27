"""Regressions from the DATA-03 review, using fictional records only."""
from copy import deepcopy
from pathlib import Path
import unittest
from unittest.mock import patch

from contracts import validate
from contracts.validate import ContractError, load_json, validate_extraction, validate_review


EXAMPLES = Path(__file__).resolve().parents[1] / 'contracts/examples'


class ContractRegressionTests(unittest.TestCase):
    def setUp(self):
        self.raw = load_json(EXAMPLES / 'extraction.rules.completed.json')
        self.verified = load_json(EXAMPLES / 'review.verified.json')

    def test_integral_float_pages_follow_json_schema_integer_semantics(self):
        self.raw['document']['page_count'] = 1.0
        self.raw['document']['pages'][0]['page_index'] = 0.0
        for field, _ in validate.prediction_fields(self.raw):
            field['source']['page_index'] = 0.0
        for container in ['initial_values', 'current_values']:
            for field in self.verified[container]:
                field['sources'][0]['page_index'] = 0.0
        for change in self.verified['history'][0]['changes']:
            change['before']['sources'][0]['page_index'] = 0.0
            change['after']['sources'][0]['page_index'] = 0.0

        validate_extraction(self.raw)
        validate_review(self.verified, self.raw)

    def test_large_claimed_count_is_rejected_without_constructing_a_range(self):
        self.raw['document']['page_count'] = 100_000_000
        with patch.object(validate, 'range', side_effect=AssertionError('Unbounded range used'), create=True):
            with self.assertRaisesRegex(ContractError, 'Page-status entries'):
                validate_extraction(self.raw)

    def test_fractional_page_count_is_rejected(self):
        self.raw['document']['page_count'] = 1.5
        with self.assertRaises(ContractError):
            validate_extraction(self.raw)

    def test_verified_currency_rejects_final_newline(self):
        for container in ['initial_values', 'current_values']:
            self.verified[container][4]['value']['currency'] = 'LKR\n'
        with self.assertRaises(ContractError):
            validate_review(self.verified, self.raw)

    def test_currency_code_rejects_final_newline(self):
        for container in ['initial_values', 'current_values']:
            self.verified[container][3]['value']['value'] = 'LKR\n'
        with self.assertRaises(ContractError):
            validate_review(self.verified, self.raw)

    def test_decimal_strings_reject_final_newline(self):
        for index in [4, 9]:  # Money and quantity.
            with self.subTest(field_index=index):
                review = deepcopy(self.verified)
                for container in ['initial_values', 'current_values']:
                    review[container][index]['value']['value'] += '\n'
                with self.assertRaises(ContractError):
                    validate_review(review, self.raw)

    def test_identifiers_hashes_and_labels_reject_final_newline(self):
        for path in [('run_id',), ('document', 'source_sha256'),
                     ('document', 'document_id'), ('method', 'ocr', 'input_sha256')]:
            with self.subTest(path=path):
                record = deepcopy(self.raw)
                parent = record
                for key in path[:-1]:
                    parent = parent[key]
                parent[path[-1]] += '\n'
                with self.assertRaises(ContractError):
                    validate_extraction(record)
        self.raw['predictions']['header_fields'][0]['fieldtype'] += '\n'
        with self.assertRaises(ContractError):
            validate_extraction(self.raw)

    def test_each_timestamp_location_rejects_submicrosecond_precision(self):
        for location in ['extraction', 'review', 'correction', 'verification']:
            with self.subTest(location=location):
                raw, review = deepcopy(self.raw), deepcopy(self.verified)
                timestamp = '2026-11-26T10:02:00.1234569Z'
                if location == 'extraction':
                    raw['created_at'] = '2026-11-26T10:00:00.1234569Z'
                elif location == 'review':
                    review['created_at'] = '2026-11-26T10:01:00.1234569Z'
                else:
                    index = 0 if location == 'correction' else 1
                    review['history'][index]['occurred_at'] = timestamp
                with self.assertRaises(ContractError):
                    validate_review(review, raw)

    def test_reversed_submicrosecond_events_are_not_silently_truncated(self):
        self.verified['history'][0]['occurred_at'] = '2026-11-26T10:02:00.1234569Z'
        self.verified['history'][1]['occurred_at'] = '2026-11-26T10:02:00.1234561Z'
        with self.assertRaises(ContractError):
            validate_review(self.verified, self.raw)

    def test_reversed_microsecond_events_are_rejected_for_chronology(self):
        self.verified['history'][0]['occurred_at'] = '2026-11-26T10:02:00.123456Z'
        self.verified['history'][1]['occurred_at'] = '2026-11-26T10:02:00.123455Z'
        with self.assertRaisesRegex(ContractError, 'Audit event times must be chronological'):
            validate_review(self.verified, self.raw)

    def test_microseconds_lowercase_and_timezone_offsets_remain_supported(self):
        self.verified['history'][0]['occurred_at'] = '2026-11-26t15:32:00.123456+05:30'
        self.verified['history'][1]['occurred_at'] = '2026-11-26t10:02:00.123457z'
        validate_review(self.verified, self.raw)


if __name__ == '__main__':
    unittest.main()
