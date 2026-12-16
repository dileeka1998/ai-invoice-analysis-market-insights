# DocILE Task 2 OCR boundaries and learned row grouping

This exploratory study starts from the local [ensemble with SPOTS splitting](DOCILE_ENSEMBLE_TRIAL.md).
The date rules were developed after inspecting validation errors. The priced variant was
added after reviewing the unguarded split. Treat the results as development estimates.
The 124 unseen invoices and their strict subset of 108 have already been inspected.
A gain here cannot establish an official full-test score or a causal effect of fine-tuning.

## Reproduce in PowerShell

Run from the repository root in the existing data environment. No network, GPU, or test
documents are needed. Use the private ensemble run below or pass a reproduction from the
previous study with `--base`. The runner checks the saved hashes and baseline counts.

```powershell
.\.venv-data05\Scripts\python.exe -B -m unittest tests.test_docile_boundary_rows tests.test_docile_ensemble_trial tests.test_docile_roberta_comparison tests.test_docile_schedule_dates
if ($LASTEXITCODE -ne 0) { throw "Tests failed" }
$runs = ".local-runs/docile-organizer-reproduction"
$base = "$runs/ensemble-20261215-231728"
$output = "$runs/boundary-rows-$(Get-Date -Format yyyyMMdd-HHmmss)"
.\.venv-data05\Scripts\python.exe -B -m tools.docile_boundary_row_trial --base $base --output $output
if ($LASTEXITCODE -ne 0) { throw "Validation failed" }
$report = Get-Content -Raw "$output/comparison.json" | ConvertFrom-Json
$report.cohorts.validation.scores.priced.lir
$report.cohorts.validation.changes.priced
$report.cohorts.validation.comparisons.priced_vs_base
$report.cohorts.zero.scores.priced.lir
```

Keep all artifacts under the private run directory. Each run saves five prediction files,
the model coefficients in `row-model.json`, per-document edit and matching counts, and
`comparison.json` with hashes, cohort results and paired intervals. The 2026-12-15 run
used `boundary-rows-20261215-232508`. All five prediction files were reloaded and checked
with DocILE's dataset evaluator for the full validation, unseen, strict, familiar and
unseen-without-schedule cohorts.

## Methods

- **Stacked** splits a date prediction with two complete slash dates on separate lines.
  Both OCR words must match the text in order, occupy separate vertical spans and jointly
  cover exactly the same OCR pseudo-character centers without overlap. Reject collisions
  with another date field. Both dates keep the original row, page and confidence.
- **Priced** additionally requires a unit price and an amount on the same page and row.
  No layout IDs are used to select edits.
- **Weekday** independently expands a date to include a single adjacent two-letter
  weekday and comma when the expanded box adds only that prefix's OCR centers.
- **Rows** fits L2-regularized logistic regression on annotated fields from the 2,985
  fitting documents, disjoint from validation. Each field is paired with up to the next
  12 fields in page and vertical order, stopping at a vertical gap above 0.06 of page height.
  The 742,948 pairs include 138,209 same-row examples. Inputs are relative geometry
  and field types. Row IDs supply fitting labels only for the classifier.
  At inference, predicted row IDs define the starting partition. Split a row only at
  a unique vertical cut with a repeated non-date, non-description type and all
  cross-cut scores at most 0.10. Protect shared date types. Join isolated same-page
  pairs of rows with disjoint types and at least one field-pair score of 0.98 or higher.
  These cutoffs are exploratory choices. The classifier learns on annotated boxes,
  which may differ from predicted boxes. This is a lightweight pair classifier. Reproducing GraphDoc would
  require the separate neural architecture.
- **Stacked + rows** applies the same classifier after the unguarded date split.

## Micro-F1 on inspected validation data

| Variant | All 500 | Unseen 124 | Strict 108 | Excluding layout 930 |
| --- | ---: | ---: | ---: | ---: |
| Base | 73.4127% | 49.8003% | 46.9231% | 73.6301% |
| Stacked | 75.7507% | 49.6900% | 46.7945% | 73.6093% |
| Weekday | 73.3532% | 50.3329% | 47.5824% | 73.5623% |
| Rows | 73.3333% | 49.7115% | 46.8132% | 73.5397% |
| Stacked + rows | 75.6720% | 49.6014% | 46.6849% | 73.5189% |
| Priced | 75.7694% | 49.8003% | 46.9231% | 73.6301% |

The priced variant split 149 predictions across 17 invoices, all from familiar layout 930.
It changed TP/FP/FN from 7,400/2,117/3,243 to 7,694/1,972/2,949. Its gain of 2.36 points
has a descriptive 95% paired bootstrap interval of 0.00 to 6.29 points across 10,000
layout resamples. Selection on the same validation set limits interpretation. The rule
left every unseen prediction unchanged and had no effect outside layout 930.

The weekday variant changed only ten invoices across two layouts. Its unseen gain came
from three documents in one layout. The row classifier made 24 splits and 11 joins and
reduced overall and unseen F1. Keep these as separate trials. Use the priced variant as
a development candidate and preserve the base for a future paired evaluation.
