# DocILE Task 2 validation ensemble

This is an exploratory analysis of 500 previously inspected validation invoices. The 124
unseen invoices and the 108 in the strict subset come from the saved matched-exposure plan.
The strict subset belongs to the unseen subset. Neither is an independent test after tuning.
Report official full-test and zero-shot results separately. This two-model experiment does
not isolate the effect of fine-tuning LayoutLMv3.

## Reproduce locally

From the repository root, use the existing data environment and cached inputs. The script
checks the archive, RoBERTa predictions, combined LayoutLMv3 predictions and cohort plan
against the hashes in the private `roberta-comparison-20261215-230000/comparison.json`.
It also uses the project's fitting manifest and checks it against the official splits.

```powershell
.\.venv-data05\Scripts\python.exe -B -m unittest tests.test_docile_ensemble_trial tests.test_docile_roberta_comparison tests.test_docile_schedule_dates
$output = ".local-runs/docile-organizer-reproduction/ensemble-$(Get-Date -Format yyyyMMdd-HHmmss)"
.\.venv-data05\Scripts\python.exe -B -m tools.docile_ensemble_trial --output $output
if ($LASTEXITCODE -ne 0) { throw "Ensemble evaluation failed" }
$report = Get-Content -Raw "$output/comparison.json" | ConvertFrom-Json
$report.cohorts.validation.scores.spots.lir
$report.cohorts.validation.splits | ConvertTo-Json -Depth 6
```

Each run requires a fresh private folder. Keep prediction files, OCR, and `decisions.json`
local. The report records code and input hashes plus checksums for decisions and the three
saved prediction files. No checkpoint training, network requests or portal access are needed.

## Experimental design

1. Score the released RoBERTa validation predictions and the existing LayoutLMv3 predictions
   with the description and schedule corrections. Check both against the earlier comparison.
2. Apply the same guarded description joins and schedule filter to RoBERTa. Keep a field
   if its score is at least 0.99 or the corrected LayoutLMv3 predictions contain its type
   on the same page with the same nonempty set of OCR pseudo-character centers.
   Keep RoBERTa's row IDs. This is the `hybrid` control.
3. For `spots`, split quantity or unit fields containing an integer followed by SPOTS,
   ignoring case and allowing whitespace before the number and suffix. Estimate the
   boundary by character count. Preserve the row, page, score and outer bounds.
   The same rule on raw RoBERTa gives the `raw_spots` control. This adapts a
   [competition post-processing rule](https://github.com/SPRATeam-USTC/DocILE-Competition/blob/main/LIR/post_process/process_result_new.py#L154-L179)
   to the cached predictions.
4. For `extended`, also try alphabetic unit suffixes observed at least five times across at
   least two fitting layouts in 2,985 fitting documents. Allow a decimal comma or point.
   These support cutoffs are exploratory choices. Keep this variant separate.
5. Recompute DocILE row matching for each changed list. Pool TP, FP and FN to calculate
   micro-F1. Report description, quantity and unit metrics separately. Layout IDs are used
   for fitting support and evaluation breakdowns only. Validation labels never select edits.

## Validation F1 in percent

| Variant | All 500 | Unseen 124 | Strict 108 |
| --- | ---: | ---: | ---: |
| LayoutLMv3 with existing corrections | 68.7411 | 45.9209 | 43.5509 |
| RoBERTa | 70.1240 | 46.4734 | 43.7259 |
| RoBERTa with existing corrections | 70.5825 | 48.1240 | 45.3212 |
| Raw RoBERTa with SPOTS | 71.8069 | 46.4734 | 43.7259 |
| Hybrid | 71.7314 | 49.8003 | 46.9231 |
| Hybrid with SPOTS | 73.4127 | 49.8003 | 46.9231 |
| Extended unit vocabulary | 73.0335 | 49.8003 | 46.9231 |

The narrow split changed 113 predictions on 16 documents, all in familiar layout 930.
Excluding this layout, both the hybrid and its SPOTS variant scored 73.6301%.
The narrow split changed overall TP/FP/FN from 7,190/2,214/3,453 to 7,400/2,117/3,243.
The gain supplies no evidence of improved unseen-layout generalization.

The extension split 28 additional quantities ending in M across nine documents in
layout 554. All 28 previously matched a complete quantity. The extension lost 28 true
positives and added 56 false positives. Keep it as a negative result. Use the hybrid
with SPOTS as the local development reference and retain the hybrid alone as a control.
Neither splitting rule changed unseen predictions.

Both runs produced identical prediction and decision hashes. The saved predictions were
reloaded and checked with DocILE's dataset evaluator on the full validation, unseen,
strict, familiar and unseen-without-schedule cohorts.
