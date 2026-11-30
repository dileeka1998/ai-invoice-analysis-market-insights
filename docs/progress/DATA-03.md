# DATA-03 Shared extraction and review contracts

[Stage index](README.md) | [Project README](../../README.md)

## Purpose and delivered work

DATA-03 provides a common format for invoice predictions from the OCR/rules baseline and LayoutLMv3. It also defines a separate review record so human corrections remain distinct from the original predictions used for research evaluation.

The implemented format is version `0.1.0`, currently a review draft. This stage delivers schemas, validation code, fictional examples, an export adapter and automated tests. It does not run an OCR engine, train a model or process a real invoice.

| Delivered component | What it does |
| --- | --- |
| Shared extraction record | Records the document, method, run, source fingerprints, processing state, header fields and line-item groups. |
| Source locations | Preserves zero-based page indexes and normalised bounding boxes on the original rendered page. |
| Separate review record | Stores initial and current typed values with correction, verification and reopening history. |
| Schema and semantic validation | Checks record structure, source references, processing consistency, revisions and provenance. |
| Raw DocILE adapter | Converts terminal raw predictions into KILE or LIR field-list mappings. |
| Fictional examples and tests | Demonstrate supported records and check both valid and invalid cases without private data. |

## Important behaviour

- Header fields and individual field occurrences have IDs. Line-item fields retain their row associations, including when two rows contain identical descriptions or amounts.
- Original predicted text is preserved. Normalised money and decimal values use strings; money carries a currency. An unresolved value is `null`, not zero.
- Source boxes use `[left, top, right, bottom]` coordinates between `0` and `1`. The first page has `page_index: 0`.
- Corrections retain the originating prediction reference. Manual additions use new field IDs without invented raw-prediction references. Audited label, row and source-location corrections remain possible.
- A verified record must be reopened before further editing. Partial extraction can be reviewed but cannot be verified.
- Failed and unsupported terminal results cannot contain pending pages. `PAGE_NOT_ATTEMPTED` must be an error identifying a failed page.
- The adapter rejects review records and unfinished jobs. It retains failed documents with empty predictions and successful-page predictions from partial results.

Validation establishes structural consistency, not factual extraction accuracy. Persistent storage must still enforce raw-record immutability, permissions and authoritative review revisions when the application is implemented.

## Code map

| File or directory | Responsibility |
| --- | --- |
| [common.schema.json](../../contracts/v0.1.0/common.schema.json) | Shared locations, confidence, typed values, timestamps and audit events. |
| [extraction.schema.json](../../contracts/v0.1.0/extraction.schema.json) | Original prediction records and processing information. |
| [review.schema.json](../../contracts/v0.1.0/review.schema.json) | Review snapshots, status and history. |
| [validate.py](../../contracts/validate.py) | JSON loading, schema checks, semantic rules and validation CLI. |
| [docile_adapter.py](../../contracts/docile_adapter.py) | Raw KILE and LIR format export. |
| [Example manifest](../../contracts/examples/manifest.json) | Lists seven extraction examples and four review examples, with their source bindings. |
| [test_contracts.py](../../tests/test_contracts.py) | Core contract and workflow tests. |
| [test_contract_regressions.py](../../tests/test_contract_regressions.py) | Page, string and timestamp boundary regressions. |
| [test_data03_completion.py](../../tests/test_data03_completion.py) | Provenance, terminal states, repeated rows and export checks. |
| [test_prepare_docile_pilot.py](../../tests/test_prepare_docile_pilot.py) | Synthetic-archive checks for the supporting preparation script. |

See the [technical contract guide](../../contracts/README.md) and [field mappings](../FIELD_MAPPING.md) for the full representation rules.

## Prerequisites and setup

Run the commands below in **PowerShell from the repository root**. Python 3.12 is the tested interpreter family. The contract environment is separate from the future model-training environment.

For a fresh checkout with Python 3.12 and the Windows Python launcher installed:

```powershell
py -3.12 -m venv .venv-contracts
.\.venv-contracts\Scripts\python.exe -m pip install -r .\requirements-contracts.lock
```

If this environment already exists with the locked dependencies installed, skip its creation and installation. No activation is required because every command explicitly selects the environment's interpreter.

The installation may require access to the package index. After dependencies are installed, the examples and tests run offline. No DocILE token, dataset archive, GPU, model weights, database or application server is required for this stage's checks.

Check the environment:

```powershell
.\.venv-contracts\Scripts\python.exe -m pip check
```

Expected output and exit code:

```text
No broken requirements found.
```

Exit code: `0`.

## Run the example validation

```powershell
.\.venv-contracts\Scripts\python.exe -m contracts.validate --examples
```

Expected output:

```text
Validated 11 fictional examples. No dataset or model was used.
```

Exit code: `0`. This includes successful, missing-field, partial, failed, unsupported and queued records, plus review and verification examples. A failed extraction example passes validation when it correctly represents a failure; it does not mean extraction succeeded.

In this command, `-m contracts.validate` runs the validator as a package module. `--examples` selects the example manifest rather than a single input file.

## Validate one reviewed record

A review needs its original extraction as context:

```powershell
.\.venv-contracts\Scripts\python.exe -m contracts.validate contracts/examples/review.verified.json --extraction contracts/examples/extraction.rules.completed.json
```

Expected output:

```text
Contract validation passed. This does not establish factual accuracy or authorisation.
```

Exit code: `0`.

For a manual walkthrough, compare the original [extraction example](../../contracts/examples/extraction.rules.completed.json) with the [corrected review](../../contracts/examples/review.corrected.json). The raw invoice number remains `DEMO-001`; the reviewed value becomes `DEMO-001-CORRECTED`. The change is recorded in history rather than written back into the raw prediction.

## Demonstrate raw line-item export

The adapter is a Python function, not a separate CLI. Run this PowerShell block from the repository root:

```powershell
@'
from contracts.validate import load_json
from contracts.docile_adapter import to_docile

raw = load_json("contracts/examples/extraction.rules.completed.json")
mapping = to_docile(raw, "LIR")
fields = mapping[raw["document"]["document_id"]]
print("Line-item fields:", len(fields))
print("Row identifiers:", sorted({field["line_item_id"] for field in fields}))
print("First description:", fields[0]["text"])
'@ | .\.venv-contracts\Scripts\python.exe -
```

Expected output:

```text
Line-item fields: 5
Row identifiers: [0]
First description: Printing paper
```

Exit code: `0`. `LIR` selects line-item fields and row IDs; `KILE` selects header fields. The adapter preserves raw values and locations. It does not calculate precision, recall or F1.

## Demonstrate an invalid result being rejected

This changes a fictional record in memory only. No example file is overwritten:

```powershell
@'
from contracts.validate import ContractError, load_json, validate_extraction

raw = load_json("contracts/examples/extraction.rules.completed.json")
raw["predictions"]["header_fields"][0]["source"]["bbox"] = [0.8, 0.1, 0.2, 0.3]
try:
    validate_extraction(raw)
except ContractError as error:
    print("Expected rejection:", error)
else:
    raise SystemExit("Unexpected acceptance of an invalid source box.")
'@ | .\.venv-contracts\Scripts\python.exe -
```

Expected output:

```text
Expected rejection: Source box must have positive width and height.
```

This demonstration exits with code `0` because it catches the expected rejection. Running the validator CLI against an invalid input instead returns exit code `1`.

## Run the automated tests

Run the complete repository suite:

```powershell
.\.venv-contracts\Scripts\python.exe -m unittest discover -s tests -v
```

Expected summary for this implementation:

```text
Ran 88 tests in ...s

OK
```

Exit code: `0`, with no failures, errors or skipped tests. The duration varies by machine. The total includes supporting synthetic data-preparation tests; it is not a count of model experiments.

To inspect only the focused DATA-03 completion checks:

```powershell
.\.venv-contracts\Scripts\python.exe -m unittest discover -s tests -p test_data03_completion.py -v
```

Expected summary: `Ran 16 tests` followed by `OK`, exit code `0`.

These tests cover stable provenance, legitimate corrections, partial verification, terminal states, never-attempted pages, repeated rows, wrong row associations remaining visible in export, and raw-only benchmark output. They do not replace official dataset evaluation or a model-accuracy experiment.

## Completion boundary and next stages

DATA-03 establishes the representation and validation foundation for the comparison. Both method identities can use the same contract, but the examples are not predictions from implemented extractors. Correctly representing a row assignment does not prove that a model assigned the row correctly.

| Next responsibility | Stage |
| --- | --- |
| Load shared OCR and run a fitting-only LayoutLMv3 forward/backward feasibility pilot | DATA-02 |
| Complete duplicate/layout leakage checks and freeze split manifests | DATA-04 |
| Pin the official scorer; verify correct versus wrong-row scoring; define target labels, matching, failure accounting and time/memory measurement boundaries | DATA-05 |
| Implement real baseline and learned extraction methods | BASE and MODEL stages |
| Enforce stored raw-record immutability, permissions and the review interface | APP stages |

The full official scorer, model training, live invoice upload, long-document chunking and analytical canvas are not implemented by this stage. No accuracy improvement, benchmark F1 or processing-efficiency result is claimed here.
