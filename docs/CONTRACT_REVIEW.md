# DATA 03 review guide

Version 0.1.0 was prepared on 26 November 2026. **Status: awaiting your review. No commit or push has been made.** This is the shared format, validation and fictional examples; it is not an extraction model, normalisation engine, database or application implementation.

## What to review first

Read this guide, then open [the successful OCR/rules example](../contracts/examples/extraction.rules.completed.json) and [the corrected review example](../contracts/examples/review.corrected.json). The raw example is deliberately fictional. Its invoice gross total is 11,500.00 LKR while its amount due is 8,000.00 LKR. The format preserves both without assuming why they differ.

Two linked records serve different jobs:

| Record | Contents | Use |
| --- | --- | --- |
| Extraction result | Original predicted text, DocILE labels, page/rectangle, row group, scores, method/configuration and processing status | Research scoring and original evidence |
| Review record | Initial normalised values, current values and chronological correction/verification events | Human review and later verified-data analysis |

Changing the review record does not change the extraction predictions. Field occurrences have their own IDs, so repeated labels or identical-looking purchases are not silently collapsed.

## Decisions to check

1. **Missing data:** an absent prediction is omitted; a failed normalisation is null. Neither becomes zero. Manual additions and removal of false positives require audit events.
2. **Money:** normalised amounts are decimal strings with an explicit currency, not floating-point JSON numbers. Gross/net totals, gross/net prices and amount due remain separate. Dates use ISO calendar dates after normalisation; original text is retained in extraction.
3. **Source links:** pages are zero-based internally; the interface displays page_index + 1. Boxes are [left, top, right, bottom] between 0 and 1 on the original rendered page. Cropped/deskewed/chunk coordinates must be mapped back before export.
4. **Confidence:** unavailable means null, not 0. Each score declares unavailable, heuristic, probability or logit. A probability-looking score is not evidence of calibration, and rule/model scores are not automatically comparable.
5. **Processing versus verification:** completed extraction means all pages were processed, not that all predictions are correct or all desired fields were found. Partial/failed/unsupported results cannot become verified. Optional unresolved values can stay null; analysis commands will still need their own required-field and currency checks.
6. **Correction history:** correction, verification and reopening events advance the revision number. A verified record must be reopened before editing, then verified again. The reference update validator rejects changes to earlier history or the initial snapshot.
7. **Research export:** only raw extraction records can be converted to the DocILE prediction layout. Corrected records are rejected. The adapter is not the official scorer, and these examples are not measured research results.

The business-required fields for verification/analytics, extraction target-label set, thresholds, full experimental protocol and authentication rules remain separate implementation/research decisions. Transport support for a label is not a promise that the model supports it. Validation checks representation and consistency; it cannot prove the source text is factually correct or that an actor is authorised.

## Files prepared

- [Technical contract guide](../contracts/README.md).
- [Field mapping and normalisation rules](FIELD_MAPPING.md).
- Three JSON Schema documents under `contracts/v0.1.0/`.
- Seven extraction examples and four review examples under `contracts/examples/`.
- Reference validator and raw DocILE adapter under `contracts/`.
- Tests under `tests/test_contracts.py` and pinned dependencies in `requirements-contracts.lock`.

## Checks you can run

An isolated `.venv-contracts` environment has been prepared on this machine. From the repository root:

```powershell
.\.venv-contracts\Scripts\python.exe -m contracts.validate --examples
.\.venv-contracts\Scripts\python.exe -m unittest discover -s tests -v
```

To inspect one review record with its required source context:

```powershell
.\.venv-contracts\Scripts\python.exe -m contracts.validate contracts/examples/review.verified.json --extraction contracts/examples/extraction.rules.completed.json
```

For a clean environment using a compatible Python installation:

```powershell
py -m venv .venv-contracts
.\.venv-contracts\Scripts\python.exe -m pip install -r requirements-contracts.lock
```

The environment was tested with Python 3.12.14 on Windows. This is a small contract-validation environment, not the future AI-training environment. No model weights or restricted dataset files are required by the examples or tests.

## Precommit review fixes

On 27 November 2026, the unreleased draft was tightened after code review. Page checks avoid allocation from declared counts and safely handle integral numeric indexes. Structured strings reject final newlines. Timestamps accept at most six fractional second digits so chronology cannot lose precision. Shared prediction and issue schema definitions remove duplication. Regression tests use fictional records only. Commit messages remain subject to student review before any commit.

## Review outcome

DATA-03 is marked Review, not Done. After you review the choices, we can revise them and agree the first contract version. All changes remain local and uncommitted. The dated Word progress report remains unchanged as a historical checkpoint.
