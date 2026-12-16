# Guarded date filtering and description merging

The frozen organizer model labeled dates in a broadcast log beneath the invoice total as line-item dates. Inspection of four validation documents in layout 938 informed the date rule. They also belong to the previously defined strict cohort. All scores below are retrospective development measurements.

## Results

Row-aware micro-F1 over all DocILE line-item fields, with the same frozen checkpoint and OCR in all four arms.

| Validation cohort | Invoices | Frozen | Description merge | Date filter | Combined |
| --- | ---: | ---: | ---: | ---: | ---: |
| All | 500 | 68.1064% | 68.2337% | 68.6125% | 68.7411% |
| Zero-shot | 124 | 43.0430% | 43.1621% | 45.7862% | 45.9209% |
| Strict | 108 | 40.3483% | 40.3483% | 43.5509% | 43.5509% |
| All excluding layout 938 | 496 | 68.6729% | 68.8017% | 68.6729% | 68.8017% |
| Zero-shot excluding layout 938 | 120 | 46.1343% | 46.2712% | 46.1343% | 46.2712% |
| Strict excluding layout 938 | 104 | 43.9642% | 43.9642% | 43.9642% | 43.9642% |

Across 500 documents, the combined result gained eight matches and lost none. False positives fell from 2,946 to 2,771. The existing description rule joined 15 groups on six invoices. The date rule removed 34, 45, 43 and 30 false predictions on four other invoices. The 16 missed billing fields on those invoices remained missing.

On zero-shot validation the combined gain of 2.8780 percentage points came entirely from precision. True positives stayed at 546 and false positives fell from 794 to 635. The date filter made no changes outside layout 938. This experiment provides no evidence of date-filter gains on other layouts or the official test. The 108-document split is retained for comparability with the [matched exposure study](DOCILE_MATCHED_EXPOSURE.md). It includes the cases used to design this rule.

## Procedure

The [date filter](../tools/docile_schedule_dates.py) uses raw OCR geometry and predictions only. It looks for at least three distinct date centers below an English invoice total, each followed by a nearby clock time with seconds. If a decimal price aligns with any candidate, it protects the whole page. Otherwise it suppresses only line-item date predictions covering a candidate center on the same page. It preserves AP-only predictions. Relative to the exploratory screen, the implementation checks horizontal coverage as well as vertical alignment, validates clock ranges and protects comma-decimal prices.

The rule can miss non-English headings, split OCR tokens or different date formats. A real table without visible decimal prices could still be misclassified. The fitting OCR screen found 40 price-protected pages containing 689 aligned annotated dates among 2,985 documents. No fitting page passed the removal rule. This is a screening check with annotations, not a fitting prediction score.

The [trial](../tools/docile_schedule_trial.py) recomputes the existing [guarded description merge](../tools/docile_within_row_merge_trial.py) before filtering dates in the combined arm. It verifies the frozen and description-only results, recomputes official row matching for changed predictions, and compares individual gold matches on each document. The discovery layout ID is used only to report sensitivity. The study does not train, score test data or change the official exports.

## Reproduce locally

Run from the application repository with the private organizer reproduction, existing column-check report, matched exposure plan and annotated train/validation archive in place.

```powershell
$run = '.local-runs/docile-organizer-reproduction'
$output = "$run/schedule-validation-" + (Get-Date -Format 'yyyyMMdd-HHmmss-fff')
& .\.venv-data05\Scripts\python.exe -B -m tools.docile_schedule_trial --output $output
if ($LASTEXITCODE -ne 0) { throw 'Schedule validation failed.' }
(Get-Content "$output/comparison.json" -Raw | ConvertFrom-Json).cohorts.zero.changes
```

The first verified run is in `.local-runs/docile-organizer-reproduction/schedule-validation-20261215-01/`. Keep the report, decisions and both validation prediction files private. Decision indices refer to the original prediction list for each document and use zero-based indexing.
