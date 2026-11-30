# Shared extraction and review contracts

Version 0.1.0 is a review draft. It defines the transport format and reference consistency rules for the OCR/rules baseline, LayoutLMv3 extraction and invoice-review workflow.

## Structure

```text
contracts/
  v0.1.0/common.schema.json       Locations, scores, typed values and audit events
  v0.1.0/extraction.schema.json   Original extraction result
  v0.1.0/review.schema.json       Review snapshots and correction history
  examples/                      Fictional payloads and their manifest
  validate.py                    JSON Schema and semantic validation
  docile_adapter.py              Original predictions to DocILE field lists
```

The schemas use JSON Schema Draft 2020-12. URN references are registered locally; validation does not retrieve schemas from the network. Objects reject undeclared properties and require schema_version 0.1.0. After release, changes that alter the contract require an explicit new version. The unreleased 0.1.0 draft was tightened during precommit review on 27 November 2026. Use both JSON Schema and the semantic checks; schema-only validation cannot enforce every cross-field rule.

## Extraction result

An extraction record identifies the run, input document/hash, origin, method revision/configuration, OCR input hash and page statuses. Each header prediction is an occurrence with its own field ID. Each line-item group has a document-scoped integer ID and fields. Groups and occurrences are not dictionary entries keyed only by semantic label: repeated fields must remain representable.

Preserve `text`, `fieldtype`, source `page_index`/`bbox`, confidence semantics, the DocILE `use_only_for_ap` flag and optional chunk IDs. The OCR fingerprint identifies the exact prepared OCR artifact consumed by the methods; preparation must save/hash that artifact consistently before the experiment. A hash-shaped string is not a checksum verification performed by this validator.

Treat stored extraction records as immutable. Rerunning extraction creates a new run_id and review binding. The storage layer must enforce immutability; this library cannot prevent callers from mutating an in-memory dictionary or forging a document hash.

Coordinates refer to the original rendered source page before crop, deskew or chunking. Use top-left origin and normalised [left, top, right, bottom] with positive area. Pages are zero-based, listed once in ascending order, and must cover page_count. Supported single raster images have one page. No PDF/image processing is implemented here.

### Processing states

| State | Rules |
| --- | --- |
| queued | No predictions or terminal errors; known pages remain pending |
| processing | Progress snapshot; no final predictions or terminal errors |
| completed | Every page completed; input/OCR fingerprints present; no terminal errors |
| partial | Successful and unsuccessful pages; structured error; no pending pages; predictions only on completed pages |
| failed | No successfully processed or pending pages; no predictions; structured error |
| unsupported | Known pages are all unsupported; no predictions; structured error explaining the unsupported input |

If an otherwise completed run finds no fields, return an explicit NO_FIELDS_FOUND warning. Missing individual fields may be reported as warnings. Completion is not accuracy or business completeness. A partial result is inspectable but cannot be verified. Unsupported input can have unknown page_count and an empty pages list.

Pages that have not yet been attempted may be pending only while the document is queued or processing. If a terminal run stops before attempting a known page, record that page as failed with a PAGE_NOT_ATTEMPTED error carrying its page index. This reserved code is valid only in errors and must identify a failed page; it cannot refer to a completed page, omit its index or appear only as a warning. Partial results can retain successful pages alongside failed or unsupported pages, but cannot contain pending pages. Do not export queued or processing snapshots as final benchmark results.

### Scores

`confidence.score_type` is unavailable, heuristic, probability or logit. Unavailable requires value null; probability requires a finite value in [0,1]; other score types require a finite number. Declaring probability does not establish calibration. Do not use one common confidence threshold across methods without separately justifying the semantics.

## Review record and updates

A review binds to exactly one document_id and extraction_run_id. `initial_values` holds one normalised entry per original prediction, preserving label, row group and source references. Normalisation may return null if a value cannot be resolved. Initial normalisation is application work; the reference validator does not parse arbitrary invoice text or decide ambiguous dates/currencies.

`current_values` is a snapshot obtained by replaying history. Values use text, decimal, money, date or currency types; decimals/money are strings, and money keeps an explicit nullable currency. See [field mappings](../docs/FIELD_MAPPING.md). History events include actor_id, timestamp and sequential from/to revisions:

- `correct`: before/after values for additions, changes or removals. Null before means add; null after means remove. Empty/no-op corrections are rejected.
- `verify`: sets status to verified. Processing must be completed, at least one value resolved, and populated values must have source locations. Money must have an explicit currency.
- `reopen`: requires a verified record and a reason, then clears verification. A later correction and verification are separate events.

Prediction-backed review fields retain exactly their own original field ID in source_prediction_ids. A correction cannot replace that origin with another existing prediction or clear it. Manual additions use a new field ID and an empty source_prediction_ids list, with source locations entered by the reviewer. Labels, row assignments, values and current source boxes may be corrected through the existing audit event; a source-box correction does not rewrite the original prediction location.

Initial status is extracted at revision 0. Corrections/reopening produce corrected status. Each event increments the revision once. To add a missed field manually, use a new field ID, appropriate row group, source location and no invented raw-prediction reference.

`validate_review(record, extraction)` checks source binding and event replay. `validate_review_update(previous, updated, extraction)` additionally rejects rewritten initial values or earlier events. The backend must supply the authoritative stored previous version, enforce actor permissions and reject stale writes transactionally; these are not authentication/database implementations.

Null optional values may remain in a verified record. Verification records review action; it is not proof of all business-required data being available. Before analytics, commands must enforce their required values, currencies and inclusion policy. No aggregate amount is calculated by this package.

## DocILE format adapter

`to_docile(extraction, "KILE")` exports header-field predictions; `to_docile(extraction, "LIR")` exports row fields and line_item_id. It preserves original text, location, score and AP flag in a document-ID mapping. It accepts extraction records only and never accesses current user corrections. A failed/unsupported result remains in the mapping with an empty prediction list rather than silently disappearing.

The adapter rejects nonterminal queued/processing results and emits integer page/row identifiers. Its terminal exports passed sixteen round trips through the official Field/BBox format modules at revision 45f1f00d184664e23b0fb657574ce07b2bfac065. This checks format compatibility, not full benchmark compliance.

The adapter does not compute metrics or establish official benchmark compliance. The study must still define eligible documents and target labels, keep failures in the evaluation policy, and run the official scorer. Raw text remains separate from normalised dates and amounts.

## Timestamp and exact string rules

Timestamps use RFC3339 calendar dates and timezone offsets with zero to six fractional second digits. Lowercase t/z and numeric offsets remain supported. More than six fractional digits and leap seconds are rejected rather than silently truncated by Python datetime. Audit events are compared at the accepted precision.

Currency codes, decimal strings, IDs, labels and fingerprints must match their whole-string patterns. A final newline is not accepted as part of these structured values. Raw predicted invoice text is preserved without this restriction. JSON Schema integers include integral numbers such as 1.0; page validation handles these without allocating from a claimed page count.

## Validation and testing

```powershell
.\.venv-contracts\Scripts\python.exe -m contracts.validate --examples
.\.venv-contracts\Scripts\python.exe -m unittest discover -s tests -v
```

Input JSON rejects duplicate keys, NaN and Infinity. CLI validation messages identify structural rules without printing invoice values. This is not a logging system for the future application.

Repeated schema construction remains unchanged: no performance bottleneck was established. DATA-05 will separate shared validation/serialization overhead from method-specific extraction time.

All example invoices, IDs, scores, revisions and hashes are fictional placeholders. No dataset annotations, access token, model run or measured performance are represented by these examples.

Sources: [JSON Schema conditionals](https://json-schema.org/understanding-json-schema/reference/conditionals), [jsonschema validation and format checking](https://python-jsonschema.readthedocs.io/en/stable/validate/), [DocILE field representation](https://github.com/rossumai/docile/blob/main/docile/dataset/field.py).
