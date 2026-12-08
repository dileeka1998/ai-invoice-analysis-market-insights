# BASE-02 Line-item baseline and development scoring

[Stage index](progress/README.md) | [Project README](../README.md)

BASE-02 adds line-item grouping to the OCR/rules header baseline. The runner uses the same cached OCR words and original bounding boxes as BASE-01 and the LayoutLMv3 pilot. It emits validated records for both headers and line items. [Header baseline](HEADER_BASELINE.md) · [Extraction contract](../contracts/README.md)

The rules align OCR words into visual rows and recognise columns from table headings. They extract descriptions, quantities, gross unit prices, and gross line amounts. Nearby wrapped descriptions can join a row on the same page. The runner assigns row IDs in page and visual order, keeps each field's page and box, and leaves missing cells absent. It ignores columns explicitly marked as net or tax. An unqualified price or amount heading can still be interpreted as gross, so price basis is a development error category. Sparse headings, continuation pages without recognised headings, and OCR alignment errors can cause missing rows.

## Run the fitting pilot

From the repository root in PowerShell, use the contract environment and prepared private DocILE pilot. [Contract environment](progress/DATA-03.md#prerequisites-and-setup) · [Pilot preparation](DATA_PILOT.md#files-and-reproduction)

```powershell
.\.venv-contracts\Scripts\python.exe -m research.baseline.run_invoice_baseline --split pilot
.\.venv-contracts\Scripts\python.exe -m unittest discover -s tests -p test_line_item_baseline.py -v
```

The fitting run reads cached OCR and PDFs for the 12 pilot invoices. The recorded run produced 12 valid records across 16 pages, with 19 line items on five invoices. The fictional tests cover wrapped text, missing quantity, net-price exclusion, page references, and rejection of reserved IDs in a tuning manifest.

## Score the tuning split

Set up the DATA-05 environment with the pinned DocILE scorer and make sure the annotated archive is in the dataset directory. [DATA-05 run guide](progress/DATA-05.md) · [Dataset setup](DATASET_AND_COMPUTE.md)

```powershell
.\.venv-data05\Scripts\python.exe -m research.baseline.run_invoice_baseline --split tuning
```

The tuning run checks the prepared split lists against the archive before opening invoice content. It processes all 527 tuning invoices and scores LIR on the invoices with at least one selected gold line-item field. Header scoring uses the entire tuning split. The scorer applies official DocILE matching to the protocol's restricted labels, using cached snapped OCR for pseudo-character positions. It also reports normalized text metrics and saves examples for the error categories it observes. [Scoring protocol](EVALUATION_PROTOCOL.md)

Each run creates a new private output directory under `.local-runs/base02/`. The tuning run saves the following files:

| File | Contents |
| --- | --- |
| `summary.json` | Split, run configuration, input fingerprints, output counts and aggregate metrics |
| `extractions/` | Contract-validated invoice records with fields, row IDs and source positions |
| `scores.json` | KILE and LIR scores, per-field counts, text metrics and error counts |
| `counts_by_document.json` | Per-document TP, FP and FN for later paired comparisons |
| `failure_examples.json` | One reproducible example per observed LIR error category, with official matching data |

## Recorded tuning results

The run validated 527 invoice records over 652 pages and predicted 278 line items across 84 invoices. Of the 527 tuning invoices, 490 had at least one selected gold line-item field.

| Scoring task | Documents | Precision | Recall | Micro-F1 | AP |
| --- | ---: | ---: | ---: | ---: | ---: |
| KILE headers | 527 | 76.0% | 28.6% | 41.51% | 22.28% |
| LIR line items | 490 | 49.2% | 5.2% | 9.41% | 2.57% |

The line-item matcher found 312 true positives, 322 false positives and 5,688 false negatives. The rules emitted zero rows on 407 of the 490 LIR-eligible invoices. The row-agnostic diagnostic found no extra matches for these predictions, so the recorded examples cover empty predictions and unmatched fields. The reserved evaluation invoices are outside this runner's permitted splits.
