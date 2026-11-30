"""Reference JSON Schema and cross-record validation for invoice contract 0.1.0."""
from __future__ import annotations

import argparse
from copy import deepcopy
from datetime import datetime
import json
import math
from pathlib import Path
import sys

from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry, Resource
from referencing.exceptions import NoSuchResource

BASE = Path(__file__).resolve().parent
SCHEMAS = BASE / 'v0.1.0'


class ContractError(ValueError):
    """Validation error containing structure/rule descriptions, not invoice values."""


def _refuse_remote(uri):
    raise NoSuchResource(ref=uri)


def _duplicates(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ContractError('Duplicate JSON object keys are not allowed.')
        result[key] = value
    return result


def _bad_constant(_):
    raise ContractError('NaN and Infinity are not valid JSON numbers.')


def load_json(path):
    with Path(path).open(encoding='utf-8-sig') as stream:
        return json.load(stream, object_pairs_hook=_duplicates, parse_constant=_bad_constant)


def validators():
    registry = Registry(retrieve=_refuse_remote)
    documents = {}
    for name in ['common', 'extraction', 'review']:
        schema = load_json(SCHEMAS / f'{name}.schema.json')
        Draft202012Validator.check_schema(schema)
        registry = registry.with_resource(schema['$id'], Resource.from_contents(schema))
        documents[name] = schema
    return {name: Draft202012Validator(schema, registry=registry, format_checker=FormatChecker())
            for name, schema in documents.items()}


def _finite(value):
    if isinstance(value, float) and not math.isfinite(value):
        raise ContractError('Non-finite numbers are not allowed.')
    if isinstance(value, dict):
        for item in value.values():
            _finite(item)
    elif isinstance(value, list):
        for item in value:
            _finite(item)


def _schema(payload, name):
    _finite(payload)
    errors = list(validators()[name].iter_errors(payload))
    if errors:
        error = errors[0]
        path = '$' + ''.join(f'[{x}]' if isinstance(x, int) else '.' + x for x in error.absolute_path)
        raise ContractError(f'{path}: schema rule {error.validator} failed.')


def _require(condition, message):
    if not condition:
        raise ContractError(message)


def _time(value):
    # The timestamp schema limits fractions to six digits, matching datetime precision.
    return datetime.fromisoformat(value.upper().replace('Z', '+00:00'))


def _location(location, page_count):
    _require(page_count is not None and location['page_index'] < page_count,
             'Source page is outside the document.')
    left, top, right, bottom = location['bbox']
    _require(left < right and top < bottom, 'Source box must have positive width and height.')


def prediction_fields(extraction):
    for field in extraction['predictions']['header_fields']:
        yield field, None
    for row in extraction['predictions']['line_items']:
        for field in row['fields']:
            yield field, row['line_item_id']


def validate_extraction(payload):
    """Validate structure/consistency only; this does not establish extraction accuracy."""
    _schema(payload, 'extraction')
    doc, processing, method = payload['document'], payload['processing'], payload['method']
    count, pages, status = doc['page_count'], doc['pages'], processing['status']
    if count is None:
        _require(not pages, 'Unknown page count must have no page-status entries.')
    else:
        _require(count == len(pages) and all(
                     page['page_index'] == index for index, page in enumerate(pages)),
                 'Page-status entries must cover every source page in order, without duplicates.')
    page_status = {page['page_index']: page['status'] for page in pages}
    _require(bool(method['rules_revision']) if method['name'] == 'ocr_rules' else bool(method['model_revision']),
             'The selected method must record its rules/model revision.')
    _require(method['model_revision'] is None if method['name'] == 'ocr_rules' else method['rules_revision'] is None,
             'Method revision metadata must match the selected extraction approach.')
    for category in ['errors', 'warnings']:
        for issue in processing[category]:
            if issue['page_index'] is not None:
                _require(count is not None and issue['page_index'] < count, 'Issue refers to an unavailable page.')
            if issue['code'] == 'PAGE_NOT_ATTEMPTED':
                _require(category == 'errors' and issue['page_index'] is not None
                         and page_status.get(issue['page_index']) == 'failed',
                         'PAGE_NOT_ATTEMPTED must be an error identifying a failed page.')
    all_fields = list(prediction_fields(payload))
    ids = [field['field_id'] for field, _ in all_fields]
    _require(len(ids) == len(set(ids)), 'Prediction field IDs must be unique across the document.')
    row_ids = [row['line_item_id'] for row in payload['predictions']['line_items']]
    _require(len(row_ids) == len(set(row_ids)), 'Line-item IDs must be unique across the document.')
    for field, row_id in all_fields:
        _location(field['source'], count)
        _require(page_status.get(field['source']['page_index']) == 'completed',
                 'Predictions may only reference successfully processed pages.')
        _require(field['fieldtype'].startswith('line_item_') == (row_id is not None),
                 'Header and line-item field labels must use the correct prediction container.')
    if status in ['queued', 'processing', 'failed', 'unsupported']:
        _require(not all_fields, 'This processing state must not expose extraction predictions.')
    if status in ['queued', 'processing', 'completed']:
        _require(not processing['errors'], 'This processing state cannot contain terminal errors.')
    if status == 'queued':
        _require(all(page['status'] == 'pending' for page in pages), 'Queued pages must be pending.')
    if status == 'completed':
        _require(count is not None and all(value == 'completed' for value in page_status.values()),
                 'Completed extraction must have successfully processed every page.')
        _require(doc['source_sha256'] is not None, 'Completed extraction needs the input fingerprint.')
        _require(method['ocr']['input_sha256'] is not None, 'Completed extraction needs the OCR-input fingerprint.')
        _require(doc['media_type'] in ['application/pdf', 'image/png', 'image/jpeg'],
                 'Completed extraction must use a supported source media type.')
        if not all_fields:
            _require(any(w['code'] == 'NO_FIELDS_FOUND' for w in processing['warnings']),
                     'Empty completed extraction needs an explicit NO_FIELDS_FOUND warning.')
    if status in ['partial', 'failed', 'unsupported']:
        _require(bool(processing['errors']), 'Unsuccessful extraction must include a structured error.')
    if status == 'partial':
        _require('completed' in page_status.values() and any(v in ['failed', 'unsupported'] for v in page_status.values()),
                 'Partial extraction needs both successful and unsuccessful pages.')
        _require('pending' not in page_status.values(), 'Partial is terminal; unfinished pages remain processing.')
    if status in ['failed', 'unsupported']:
        _require('completed' not in page_status.values(), 'Use partial for a result with successfully processed pages.')
        _require('pending' not in page_status.values(),
                 'Terminal extraction cannot contain pending pages.')
    if status == 'unsupported':
        _require(all(value == 'unsupported' for value in page_status.values()),
                 'Unsupported extraction needs unsupported page states when pages are known.')
    if doc['media_type'] in ['image/png', 'image/jpeg'] and count is not None:
        _require(count == 1, 'A supported raster image must represent one page.')
    return payload


def expected_value_kind(fieldtype):
    """Representation rules, not a frozen set of research target labels."""
    if fieldtype in ['date_issue', 'date_due', 'line_item_date']:
        return 'date'
    if fieldtype in ['currency_code_amount_due', 'line_item_currency']:
        return 'currency'
    if fieldtype.startswith('amount_') or fieldtype in [
        'tax_detail_net', 'tax_detail_tax', 'tax_detail_gross', 'line_item_amount_net',
        'line_item_amount_gross', 'line_item_unit_price_net', 'line_item_unit_price_gross',
        'line_item_tax', 'line_item_discount_amount']:
        return 'money'
    if fieldtype in ['tax_detail_rate', 'line_item_quantity', 'line_item_weight',
                     'line_item_tax_rate', 'line_item_discount_rate']:
        return 'decimal'
    return 'text'


def _review_values(values, extraction, raw):
    result = {}
    for field in values:
        fid = field['field_id']
        _require(fid not in result, 'Review field IDs must be unique.')
        _require(field['fieldtype'].startswith('line_item_') == (field['line_item_id'] is not None),
                 'Review row assignment must match the field-label namespace.')
        _require(all(source in raw for source in field['source_prediction_ids']),
                 'Review references a nonexistent raw prediction.')
        if fid in raw:
            _require(field['source_prediction_ids'] == [fid],
                     'Prediction-backed review fields must retain their originating prediction reference.')
        else:
            _require(not field['source_prediction_ids'],
                     'Manual review fields cannot claim raw prediction references.')
        if field['value'] is not None:
            _require(field['value']['kind'] == expected_value_kind(field['fieldtype']),
                     'Normalised value kind does not match the field semantics.')
        for location in field['sources']:
            _location(location, extraction['document']['page_count'])
            # JSON Schema integers include integral JSON numbers such as 0.0.
            page_index = int(location['page_index'])
            _require(extraction['document']['pages'][page_index]['status'] == 'completed',
                     'Review source must belong to a successfully processed page.')
        result[fid] = deepcopy(field)
    return result


def _can_verify(values, extraction):
    _require(extraction['processing']['status'] == 'completed',
             'Partial, failed or unsupported processing cannot be verified.')
    _require(bool(values) and any(v['value'] is not None for v in values.values()),
             'An empty or wholly unresolved record cannot be verified.')
    for field in values.values():
        if field['value'] is not None:
            _require(bool(field['sources']), 'Every populated verified field needs a source location.')
            if field['value']['kind'] == 'money':
                _require(field['value']['currency'] is not None, 'Verified money needs an explicit currency.')


def validate_review(payload, extraction):
    """Validate source binding, event replay and snapshot consistency, not actor permissions."""
    _schema(payload, 'review')
    validate_extraction(extraction)
    _require(extraction['processing']['status'] in ['completed', 'partial'],
             'Review requires a completed or partial extraction result.')
    _require(payload['document_id'] == extraction['document']['document_id'] and payload['extraction_run_id'] == extraction['run_id'],
             'Review is bound to a different document or extraction run.')
    _require(_time(payload['created_at']) >= _time(extraction['created_at']),
             'Review cannot precede the extraction result.')
    raw = {field['field_id']: (field, row) for field, row in prediction_fields(extraction)}
    state = _review_values(payload['initial_values'], extraction, raw)
    _require(set(state) == set(raw), 'Initial review must preserve one entry for every raw prediction.')
    for fid, field in state.items():
        original, row = raw[fid]
        _require(field['fieldtype'] == original['fieldtype'] and field['line_item_id'] == row
                 and field['source_prediction_ids'] == [fid] and field['sources'] == [original['source']],
                 'Initial review must retain raw field labels, row grouping and source references.')
    revision, status, previous_time, event_ids = 0, 'extracted', _time(payload['created_at']), set()
    for event in payload['history']:
        _require(event['event_id'] not in event_ids, 'Audit event IDs must be unique.')
        event_ids.add(event['event_id'])
        _require(event['from_revision'] == revision and event['to_revision'] == revision + 1,
                 'Audit revisions must advance by exactly one without gaps.')
        event_time = _time(event['occurred_at'])
        _require(event_time >= previous_time, 'Audit event times must be chronological.')
        previous_time = event_time
        if event['type'] == 'correct':
            _require(status != 'verified', 'Reopen a verified record before changing it.')
            changed = set()
            for change in event['changes']:
                fid, before, after = change['field_id'], change['before'], change['after']
                _require(fid not in changed, 'One event cannot change the same field twice.')
                changed.add(fid)
                _require(before is not None or after is not None, 'A change cannot be empty.')
                _require(before != after, 'A correction must change a value or its evidence.')
                _require(before == state.get(fid), 'Correction before-value does not match the prior revision.')
                for value in [before, after]:
                    if value is not None:
                        _require(value['field_id'] == fid, 'Change field ID does not match its payload.')
                        _review_values([value], extraction, raw)
                if after is None:
                    state.pop(fid)
                else:
                    state[fid] = deepcopy(after)
            status = 'corrected'
        elif event['type'] == 'verify':
            _require(status != 'verified', 'Record is already verified.')
            _can_verify(state, extraction)
            status = 'verified'
        else:
            _require(status == 'verified', 'Only a verified record can be reopened.')
            status = 'corrected'
        revision += 1
    current = _review_values(payload['current_values'], extraction, raw)
    _require(state == current, 'Current review values do not match replayed audit history.')
    _require(payload['revision'] == revision and payload['status'] == status,
             'Review revision/status does not match replayed audit history.')
    return payload


def validate_review_update(previous, updated, extraction):
    """Compare with the authoritative stored record to reject rewritten history."""
    validate_review(previous, extraction)
    validate_review(updated, extraction)
    for key in ['schema_version', 'kind', 'review_id', 'document_id', 'extraction_run_id', 'created_at', 'initial_values']:
        _require(previous[key] == updated[key], 'Update changed immutable review identity or initial values.')
    count = len(previous['history'])
    _require(len(updated['history']) > count and updated['history'][:count] == previous['history'],
             'Updates must append events without replacing existing history.')
    return updated


def check_examples():
    entries = load_json(BASE / 'examples/manifest.json')
    for entry in entries:
        payload = load_json(BASE / 'examples' / entry['file'])
        if entry['kind'] == 'review_record':
            validate_review(payload, load_json(BASE / 'examples' / entry['extraction_file']))
        else:
            validate_extraction(payload)
    return len(entries)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('file', nargs='?', type=Path)
    parser.add_argument('--extraction', type=Path, help='Required source extraction for a review record.')
    parser.add_argument('--examples', action='store_true', help='Validate all fictional examples offline.')
    args = parser.parse_args()
    try:
        if args.examples:
            _require(args.file is None and args.extraction is None, 'Use --examples without input files.')
            count = check_examples()
            print(f'Validated {count} fictional examples. No dataset or model was used.')
        else:
            _require(args.file is not None, 'Provide an input file or use --examples.')
            payload = load_json(args.file)
            _require(isinstance(payload, dict), 'Contract root must be a JSON object.')
            if payload.get('kind') == 'review_record':
                _require(args.extraction is not None, 'Review validation requires --extraction.')
                validate_review(payload, load_json(args.extraction))
            else:
                _require(args.extraction is None, '--extraction applies only to review records.')
                validate_extraction(payload)
            print('Contract validation passed. This does not establish factual accuracy or authorisation.')
    except ContractError as error:
        print(f'Contract validation failed: {error}', file=sys.stderr)
        return 1
    except (ValueError, OSError):
        print('Could not read a valid JSON input file. Input contents were not logged.', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
