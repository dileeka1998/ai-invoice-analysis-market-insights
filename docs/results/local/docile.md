# Local DocILE results

[Results index](../README.md) · [Official blind test](../official-docile/README.md)

These runs used the same cached DocILE OCR words and coordinates for OCR + rules and LayoutLMv3. The model also used rendered page images. The local matcher evaluated four line-item fields: description, quantity, gross unit price, and gross amount. KILE scored six selected header fields. A document qualified for LIR when it had at least one annotated field from those four types. [Scoring and measurement protocol](../../EVALUATION_PROTOCOL.md)

## Checkpoint selection on development invoices

Each checkpoint ran on the same 527 tuning invoices. Of those, 490 qualified for LIR and all 527 were scored for KILE. The independent training runs used the same base weights, recipe, and fitting order through the shorter budget. The selected checkpoint maximized development LIR micro-F1.

| Updates | LIR F1 | Precision | Recall | AP | TP | FP | FN |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 300 | 30.34% | 23.47% | 42.88% | 14.47% | 2,573 | 8,390 | 3,427 |
| 600 | 40.74% | 30.23% | 62.45% | 36.48% | 3,747 | 8,647 | 2,253 |
| 1200 | 36.55% | 25.61% | 63.82% | 18.75% | 3,829 | 11,124 | 2,171 |

| Updates | KILE F1 | Precision | Recall | AP | TP | FP | FN |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 300 | 54.77% | 46.57% | 66.49% | 50.48% | 2,359 | 2,707 | 1,189 |
| 600 | 62.49% | 64.67% | 60.46% | 50.47% | 2,145 | 1,172 | 1,403 |
| 1200 | 54.66% | 44.73% | 70.24% | 51.94% | 2,492 | 3,079 | 1,056 |

| Line-item field | F1 at 300 updates | F1 at 600 updates | F1 at 1,200 updates |
| --- | ---: | ---: | ---: |
| Description | 22.38% | 41.04% | 41.31% |
| Quantity | 25.35% | 28.30% | 34.28% |
| Gross unit price | 17.54% | 20.44% | 13.81% |
| Gross amount | 45.02% | 47.17% | 50.33% |

The 600-update model gained **10.40 points** of development LIR F1 over the 300-update model. At 1,200 updates, recall increased to 63.82% while false positives rose from 8,647 to 11,124. The 1,200-update model produced 3,979 false-positive unit prices, compared with 623 at 600 updates. The 600-update model was selected for further testing. [Training and reproduction](../../MODEL_FINE_TUNING.md#checkpoint-length-study)

## Frozen local EVAL-02 comparison

The local workload contained 91 unseen-layout and 247 familiar-layout documents. LIR used 83 unseen and 221 familiar invoices. KILE used all documents. Values below are from the original first attempts.

| Layout | Task | Method | Invoices | F1 | Precision | Recall | AP | TP | FP | FN |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Unseen | LIR | OCR + rules | 83 | 34.96% | 63.08% | 24.18% | 15.25% | 176 | 103 | 552 |
| Unseen | LIR | LayoutLMv3, 300 updates | 83 | 34.08% | 26.48% | 47.80% | 25.24% | 348 | 966 | 380 |
| Unseen | KILE | OCR + rules | 91 | 35.41% | 61.93% | 24.80% | 17.70% | 122 | 75 | 370 |
| Unseen | KILE | LayoutLMv3, 300 updates | 91 | 49.82% | 44.30% | 56.91% | 38.12% | 280 | 352 | 212 |
| Familiar | LIR | OCR + rules | 221 | 25.02% | 60.00% | 15.81% | 9.59% | 402 | 268 | 2,141 |
| Familiar | LIR | LayoutLMv3, 300 updates | 221 | 35.35% | 27.88% | 48.29% | 23.25% | 1,228 | 3,177 | 1,315 |
| Familiar | KILE | OCR + rules | 247 | 36.17% | 68.88% | 24.52% | 17.81% | 374 | 169 | 1,151 |
| Familiar | KILE | LayoutLMv3, 300 updates | 247 | 52.53% | 43.27% | 66.82% | 47.22% | 1,019 | 1,336 | 506 |

On unseen layouts the original model recovered **311/728** exact-text line-item values, compared with **152/728** for rules. On familiar layouts the corresponding counts were **1,094/2,543** and **234/2,543**. The original unseen LIR F1 difference was **−0.87 points** with a **95% paired interval of −17.34 to +20.83**. Across three primary repetitions, cached-OCR extraction p95 was **2.287 seconds** for LayoutLMv3 and **7.96 ms** for rules. All 1,040 original attempts completed. [Frozen results](../../RESERVED_EXTRACTION_EVALUATION.md#first-reserved-run) · [Paired analysis and timing](../../PAIRED_EVALUATION_ANALYSIS.md)

## Retrospective follow-ups on the original unseen layouts

Both follow-ups used the same 83 LIR-eligible documents and 728 annotated line-item fields. The filter used saved 300-update predictions. The 600-update replay used the selected checkpoint and the original confidence settings.

| Method | LIR micro-F1 | Precision | Recall | TP | FP | FN |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Frozen OCR + rules | 34.96% | 63.08% | 24.18% | 176 | 103 | 552 |
| LayoutLMv3, 300 updates | 34.08% | 26.48% | 47.80% | 348 | 966 | 380 |
| LayoutLMv3, 300 updates with line-item filtering | 34.68% | 29.32% | 42.45% | 309 | 745 | 419 |
| LayoutLMv3, 600 updates | **36.22%** | 27.89% | 51.65% | 376 | 972 | 352 |

The 300-update filter gained **0.60 points** over the original model, with a paired interval of **−1.36 to +2.37**. It removed 221 false positives and lost 39 true positives. [Filtering follow-up](../../INVOICE_EXTRACTION_COMPARISON.md#docile-unseen-layout-follow-up)

The 600-update model gained **1.27 points** over rules, with a paired interval of **−16.72 to +23.92**, and **2.14 points** over the original 300-update model, with a paired interval of **−0.83 to +5.40**. Its header F1 was **58.90%**, with **61.50% precision** and **56.50% recall** on 91 invoices. All 91 predictions completed. These intervals use paired resampling on the original local workload. [Replay and reproduction](../../MODEL_FINE_TUNING.md#retrospective-replay-on-the-original-unseen-layouts)

Original scores remain in `.local-runs/eval02/reserved-v1/scoring/`. Tuning reports remain in `.local-runs/model04/`, and the retrospective reports remain in `.local-runs/layoutlmv3-checkpoint-study/`.

## Development failure audit

The audit reused the saved 600-update predictions for all 527 tuning invoices. It reproduced the strict local counts on all 490 LIR-eligible invoices. It used the four existing line-item labels and the original cached OCR.

| Field | Strict matches | Strict extra predictions | Strict missed fields | Matches ignoring rows | Matches ignoring rows at 50% character-center overlap | Exact OCR text among misses after ignoring rows |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Description | 1,723 | 4,125 | 826 | 1,770 | 2,138 | 521 / 779 |
| Quantity | 265 | 457 | 886 | 269 | 271 | 756 / 882 |
| Gross unit price | 120 | 623 | 311 | 126 | 128 | 255 / 305 |
| Gross amount | 1,639 | 3,442 | 230 | 1,650 | 1,681 | 160 / 219 |
| **Total** | **3,747** | **8,647** | **2,253** | **3,815** | **4,218** | **1,692 / 2,185** |

- **Extra predictions are concentrated in two fields.** Descriptions and gross amounts account for 7,567 of 8,647 strict extras. Of the 8,579 extra predictions after ignoring rows, 692 landed on the exact annotated location of a different audited field. The remaining 7,887 belonged to the broad location bucket, which includes partial overlaps and predictions outside the four annotated field types. The audit found zero extras on the exact annotated location of the same field type under this check.
- **Row grouping accounted for a net 68 matches under exact localization.** Relaxing localization as well yielded another net 403 matches, 368 of them descriptions. These relaxed counts are diagnostic. The matcher can reassign pairs when its constraints change, and the relaxed results cannot establish that every added match has the right value or row.
- **OCR already carried many missed values.** Among the 2,185 fields still missed when ignoring rows, 1,692 had exact normalized OCR text in the annotated region, 363 had different OCR text there, and 130 had no OCR word center there. The check uses OCR words whose centers are inside the annotation box, in cached order. Different or absent text can also reflect the box boundary or reading order, so the audit does not directly attribute those cases to OCR.
- **Value accuracy needs its own metric.** Of the 3,747 strict field matches, 3,381 had the correct normalized text. That is 90.23% of matched values and 56.35% of all 6,000 expected values. This uses the local text normalization and counts fields individually.

The first candidate to test is a per-field confidence filter for extra description and gross amount predictions. Track quantity and unit-price recall alongside precision, since those fields often go missing even when exact OCR text is available. Use a development subset to choose thresholds, evaluate the chosen settings on a separate layout cohort, and record exact-value and exact-row results alongside LIR F1.

Run the audit from the repository root in PowerShell. It reads saved OCR, annotations, and predictions and checks its strict counts against the recorded score.

```powershell
.\.venv-data05\Scripts\python.exe -m tools.audit_layoutlmv3_lir
```

The report is written to `.local-runs/layoutlmv3-checkpoint-study/audit-600-tuning.json`. It contains aggregate and per-invoice counts for follow-up inspection. Restricted document IDs stay in that private report.

## Per-field confidence experiment

The experiment reused the 527 cached tuning predictions and grouped invoices by annotated layout cluster or shared source filename before splitting. Threshold selection used 345 invoices, of which 328 qualified for LIR. The held-out development group contained 182 invoices, of which 162 qualified. Both groups come from the development set previously used to pick the 600-update checkpoint.

The sweep tested all nine combinations of minimum confidence scores `0.00`, `0.65`, and `0.85` for description and gross amount. The policy with the highest selection LIR micro-F1 used a **0.85 description threshold** and **no gross amount threshold**. Selection F1 moved from 52.43% to 57.31%. The held-out development group evaluated the baseline and the selected policy once. The combined baseline counts matched the saved checkpoint study for each field type.

| Held-out metric | Unfiltered | Selected filter |
| --- | ---: | ---: |
| Line-item micro-F1 | 22.32% | 26.97% |
| Precision | 14.06% | 18.67% |
| Recall | 54.22% | 48.57% |
| True positives | 797 | 714 |
| False positives | 4,873 | 3,110 |
| False negatives | 673 | 756 |
| Exact values recovered | 691 / 1,470 | 636 / 1,470 |
| Exact rows among the four audited field types | 63 / 575 | 62 / 575 |

A row counted as exact when all its annotated and predicted fields in scope paired in the strict matcher and had matching normalized text. Quantity and gross unit-price true positives stayed at 163 and 53, respectively. The filter removed 1,764 extra descriptions and lost 82 matched descriptions. One gross amount also lost its match after the row assignments changed.

The filter improved F1 by **4.65 percentage points** while recovering 55 fewer exact values and one fewer exact row. Keep it as a comparison candidate. For the next app experiment, use table and row evidence to target extra predictions, and check whether it improves exact-value and exact-row recovery. This run used a development split and supplied no new official DocILE score.

```powershell
.\.venv-data05\Scripts\python.exe -m tools.evaluate_lir_confidence
```

The private report at `.local-runs/layoutlmv3-checkpoint-study/confidence-600-tuning.json` contains all nine selection policies, both held-out evaluations, and cohort membership.

## OCR table geometry experiment

The experiment reused the same saved model output and development groups as the confidence experiment. The detector used OCR positions and printed heading text. It required one recognized header with a description column and at least two subsequent OCR rows with both a description and a numeric cell. Pages without sufficient evidence kept all predictions.

Three policies tested a recognized footer, table bounds, and table bounds with numeric columns. The footer policy dropped fields on or below a recognized totals or payment row. Table bounds also dropped fields above the recognized header with a small position margin. The numeric-column policy additionally rejected numeric predictions whose field boxes fell outside the matching recognized column. The experiment left row IDs and predicted text unchanged.

| Held-out development policy | LIR F1 | False positives | Exact values | Exact rows |
| --- | ---: | ---: | ---: | ---: |
| Unfiltered | 22.32% | 4,873 | 691 / 1,470 | 63 / 575 |
| Footer only | 22.32% | 4,873 | 691 / 1,470 | 63 / 575 |
| Table bounds | 22.34% | 4,868 | 691 / 1,470 | 63 / 575 |
| Table bounds and numeric columns | 22.39% | 4,852 | 691 / 1,470 | 65 / 575 |

Selection required higher LIR F1 and at least the unfiltered counts for both exact values and exact rows. The footer-only policy qualified on selection, removing seven false positives with both exact counts intact. Its held-out results matched the baseline. The numeric-column policy was an exploratory comparison on held-out development. It removed 21 false positives and produced two additional exact rows there, after losing three exact values on selection.

The detector found one supported table on 16 of 211 held-out pages, covering 15 of 162 LIR-eligible invoices. Only one of those pages had a recognized footer. This low coverage limits conclusions about a filter that has evidence on a broader set of layouts. App extraction defaults and official scores were unaffected. A follow-up can inspect pages that lack a recognized header, including continuation pages, and test additional evidence from repeated column alignment before measuring on a fresh cohort.

```powershell
.\.venv-data05\Scripts\python.exe -m tools.evaluate_lir_table_geometry
```

The private report at `.local-runs/layoutlmv3-checkpoint-study/table-geometry-600-tuning.json` stores the scores, detection coverage, and cohort membership. The audit checked that the unfiltered counts reproduced the saved checkpoint score.

## Repeated OCR column alignment

This experiment expanded the recognized-header filter to pages without a recognized heading. It looked for at least three nearby text rows that shared two separated right-aligned numeric columns. It kept pages with insufficient or conflicting evidence intact. The added filters used either an explicit footer or that footer plus an inferred table start with room for leading wrapped text. They did not assign semantic labels to inferred columns, change predicted text, or regroup rows.

| Held-out development policy | LIR F1 | False positives | Exact values | Exact rows |
| --- | ---: | ---: | ---: | ---: |
| Unfiltered | 22.32% | 4,873 | 691 / 1,470 | 63 / 575 |
| Recognized geometry | 22.39% | 4,852 | 691 / 1,470 | 65 / 575 |
| Recognized geometry plus aligned-page footer | 22.39% | 4,852 | 691 / 1,470 | 65 / 575 |
| Recognized geometry plus aligned-page bounds | 22.35% | 4,818 | 687 / 1,470 | 65 / 575 |

Repeated alignment added evidence on 11 of 211 held-out pages beyond the 16 recognized-header pages. Ten of those 11 pages contained annotations for the audited fields. The only second-or-later page that gained evidence had no such annotations, so the held-out evaluation showed no added coverage for annotated line items on later pages. An explicit footer was available on four of the 11 added pages. On the selection group, both extensions lost exact values relative to the unfiltered baseline, so neither qualified for a fresh-layout evaluation. The held-out scores are exploratory measurements on the same local development cohort as the preceding experiment.

The aligned-page bounds removed 34 more false positives than recognized geometry on the held-out group and recovered four fewer exact values. Filtering alone cannot recover the many missed values that the development audit found in the OCR. A follow-up can use table crops or PDF text to reconstruct cells on a fixed set of missed rows and measure correct values added alongside new errors.

```powershell
.\.venv-data05\Scripts\python.exe -m tools.evaluate_lir_column_alignment
```

The private report at `.local-runs/layoutlmv3-checkpoint-study/column-alignment-600-tuning.json` contains cohort membership, coverage, and scores. The unfiltered counts were checked against the original checkpoint study.

## Reconstructing missing quantity and unit-price cells

This local experiment reused the same layout-grouped development split and cached OCR. It extracted candidate cells under recognized quantity and unit-price headings. The one-anchor policy required at least one existing same-page description or gross amount that overlapped the OCR cell for that anchor and matched its normalized text. The two-anchor policy required both. Both required one unambiguous model row, added cells only for missing field types, and skipped overlapping predictions and competing proposals. Annotations were used for scoring and for identifying the diagnostic subset after predictions were generated. Selectable PDF text was outside this run.

The fixed diagnostic subset on held-out development contained **189 missed quantities** and **123 missed gross unit prices** with exact cached OCR text in the annotated region. A miss here is an unmatched annotation under strict localization and row matching. A successful addition must match the field type, localization, row, and normalized text. Incorrect additions include both unmatched predictions and matches with incorrect text.

| Held-out development policy | LIR F1 | Exact values | Exact rows | Correct additions | Incorrect additions |
| --- | ---: | ---: | ---: | ---: | ---: |
| Unfiltered | 22.32% | 691 / 1,470 | 63 / 575 | 0 | 0 |
| At least one anchor | 22.54% | 701 / 1,470 | 63 / 575 | 10 | 10 |
| Both anchors | 22.32% | 691 / 1,470 | 63 / 575 | 0 | 0 |

The two-anchor policy qualified on selection by adding five exact quantities without introducing an unmatched prediction or losing a complete row. It made no additions on held-out development. The one-anchor policy did not meet the selection checks. It recovered nine quantities and one gross unit price on held-out development, all within the fixed subset. All 10 unmatched additions were gross unit-price predictions. The quantity-only idea came from inspecting the held-out breakdown after scoring. A follow-up can predefine a quantity-only candidate and test it on a separate layout cohort before considering any app change.

```powershell
.\.venv-data05\Scripts\python.exe -m tools.evaluate_lir_cell_reconstruction
```

The private report at `.local-runs/layoutlmv3-checkpoint-study/cell-reconstruction-600-tuning.json` contains scores, additions and errors by field, the OCR-evidenced miss counts, and cohort membership. The unfiltered counts reproduce the original checkpoint score. This run did not change app extraction defaults or official scores.

## Quantity-only replay on the original unseen layouts

The replay froze the one-anchor policy for quantity only. A recognized quantity column supplied the value and a matching description or gross amount had to link it to one unambiguous row. The policy kept existing quantities and skipped duplicate or competing proposals. Scoring used the saved 600-update predictions on the 91 original EVAL-02 unseen-layout invoices. Of those, 83 qualified for LIR. The runner verified the prediction files against their attempt logs and reproduced the archived baseline counts for every eligible invoice. This separate cohort was previously scored, so the comparison is retrospective.

| Metric | Unfiltered LayoutLMv3 | Quantity-only recovery |
| --- | ---: | ---: |
| Line-item micro-F1 | 36.22% | 37.09% |
| Correctly localized and grouped quantities | 94 / 187 | 105 / 187 |
| Exact values across all four fields | 336 / 728 | 347 / 728 |
| Exact rows across the audited fields | 16 / 275 | 16 / 275 |
| New correct quantities | 0 | 11 |
| New incorrect quantities | 0 | 0 |

All 11 recovered quantities came from the 79 baseline quantity misses whose exact text was available in the cached OCR. The candidate met the predefined review-suggestion criteria for this model replay. The number of additions remains small, and complete-row recovery stayed the same.

The same policy made zero additions when applied to the archived OCR + rules output. That parser already reads quantity cells from the same OCR table rows. The live app uses the rules-based extraction path with additional fallbacks. A review suggestion based on this hybrid needs a model-backed app trial or validation on the app's own extraction output before it can show a benefit. No app behavior or official DocILE score changed.

```powershell
.\.venv-data05\Scripts\python.exe -m tools.replay_lir_quantity_recovery `
  --run-dir .local-runs/layoutlmv3-checkpoint-study/retrospective-de65d2e96984454cbc46dee1e2ee1bdd
```

The replay writes `quantity-recovery.json` inside that private run directory. It includes the layout cohort, policy, baseline checksums, model scores, rules comparison, and proposal counts.
