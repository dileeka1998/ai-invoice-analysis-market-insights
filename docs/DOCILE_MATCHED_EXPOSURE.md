# Matched DocILE fine-tuning experiment

Does updating on familiar-layout validation documents improve performance on layouts absent from the official training set compared with replaying previously supervised documents?

This is a development experiment using the released organizer checkpoint at step 315750. Validation was already used by the organizers and in local diagnostics. Both arms use the original decoder without the guarded merge. The existing fitting-only trial and the frozen official export are unchanged.

## Run the prepared experiment manually

From the application repository in PowerShell, use the existing private study directory. The full CPU job is expected to exceed five minutes.

```powershell
$study = '.local-runs/docile-organizer-reproduction/matched-exposure-20261215-02'
.\tools\run_docile_matched_exposure.ps1 -Study $study -Stage full
```

The runner verifies the release, data splits, model, pair order and short checks before training. It uses the existing local environments, processor, upstream checkout and Poppler. It needs no downloads. It reads the test manifest for disjointness only and never runs test inference or submits predictions.

The runner saves each completed training arm and its local predictions separately. Rerunning the command after interruption reuses completed arms and prediction files. An interrupted training arm starts again from the original weights. A finished comparison cannot be overwritten.

```powershell
$r = Get-Content "$study/comparison.json" -Raw | ConvertFrom-Json
$r.scores | ConvertTo-Json -Depth 6
$r.treatment_vs | ConvertTo-Json -Depth 6
$r.passes_development_criteria
```

F1 and recall in `scores` use fractions. Gains and confidence intervals in `treatment_vs` use percentage points. Keep the study directory private. The earlier directory ending in `-01` is superseded following a checkpoint reload fix.

## Design and safeguards

- Control uses previously supervised project fitting documents. Treatment uses official validation documents from layouts represented in training. The two arms share the same layout sequence. They differ in prior document exposure and potentially other unmeasured document characteristics.
- Within each layout, use minimum-cost one-to-one matching without replacement. For each of five counts, divide the absolute difference by the larger count or one, then sum the five differences. Counts cover annotated descriptions, line-item fields, line items, OCR words and document pages. The first four describe the first page with an annotated description. OCR word counts approximate input length before tokenization.
- The plan contains 147 pairs across 74 layouts. The control and treatment have 768 and 790 descriptions, 3,059 and 3,142 line-item fields, 772 and 796 items, 28,701 and 28,993 OCR words, and 190 and 193 document pages. A separate snapped-OCR overlap check found description word coverage on all 294 planned pages. Actual encoding is checked during training. The runner stops on a missing target or changed page instead of silently replacing a document.
- Each arm starts independently from the frozen organizer weights with seed 20261208. Train the full 116-label classifier and final encoder block for one update per matched page using the existing full-label BCE recipe, AdamW at 1e-5, weight decay 0.001 and gradient clipping at 1.0.
- The primary validation cohort contains 124 documents across 60 layouts absent from official training. There is no ID or layout overlap with the adaptation documents. Ten primary documents have indirect links to the chosen adaptation documents through combined source-file and layout groups. The strict sensitivity cohort excludes components connected to any official training document or recorded tag-trace and join-review examples. It contains 108 documents across 53 layouts. Neither cohort is an untouched blind test.
- The frozen reference scored 43.0430% and 40.3483% on these two cohorts. For each arm use all LIR types, exact character-center matching and official row assignment. Resample entire layout clusters jointly across the three systems 10,000 times, recomputing micro-F1 from pooled TP, FP and FN. These intervals describe layout sampling uncertainty for one training seed.

## Short checks completed

The loss probe selected the first 20 distinct layouts in seeded pair order before observing losses. Dropout was disabled. The training objective includes all token positions. The decision uses the median per-page BCE over all labels at OCR token positions, excluding padding and special tokens.

| Probe metric | Fitting replay | Familiar validation |
| --- | ---: | ---: |
| Median original full-label BCE | 4.134e-7 | 0.015697 |
| Median valid-token BCE | 4.198e-7 | 0.015795 |
| Median description B/I BCE | 1.839e-6 | 3.831e-6 |
| Median row B/E BCE | 1.012e-6 | 0.003188 |
| Pages with missed description tokens or wrong B/E row tags on description tokens | 0/20 | 5/20 |

The median valid-token loss ratio was 37,624. Nineteen of 20 individual pairs exceeded 100 times the corresponding control loss. One treatment page accounted for 149 of 160 missed description tokens. Seven description tokens had row-boundary errors. The larger overall loss is evidence of remaining training signal. It does not predict a specific F1 gain.

The minimums were 100 planned pairs, 50 layouts, a 100-fold median valid-token loss ratio and five treatment pages with the specified errors. Both arms also completed one optimizer step, checkpoint save and reload, and scoring of the same five unused familiar validation documents. The temporary smoke checkpoints were discarded.

## Decision rule

Advance to consideration for a separate official evaluation only if treatment gains at least 1.00 point over both frozen and replay on the primary cohort, both paired 95% lower bounds exceed zero, and primary description recall is at least as high as both references. Require positive F1 gains against both references on the strict cohort. Report negative and inconclusive outcomes as well. No official export is automated.

## Reproduction

Use `-Stage check` on the prepared study to verify without training. To repeat the short checks in a new directory, run each command separately from the application repository.

```powershell
$study = '.local-runs/docile-organizer-reproduction/matched-exposure-' + (Get-Date -Format 'yyyyMMdd-HHmmss-fff')
.\tools\run_docile_matched_exposure.ps1 -Study $study -Stage plan
.\tools\run_docile_matched_exposure.ps1 -Study $study -Stage probe
.\tools\run_docile_matched_exposure.ps1 -Study $study -Stage smoke
.\tools\run_docile_matched_exposure.ps1 -Study $study -Stage check
```
