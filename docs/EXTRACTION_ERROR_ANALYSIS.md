# EVAL-04 Error analysis and research answers

[Stage index](progress/README.md) | [EVAL-02 reserved evaluation](RESERVED_EXTRACTION_EVALUATION.md) | [EVAL-03 paired uncertainty and CPU resources](PAIRED_EVALUATION_ANALYSIS.md)

## Answers to the research questions

**Main question.** On the primary unseen-layout line-item task, LayoutLMv3 scored 34.08% micro-F1 and OCR rules scored 34.96%. The difference was −0.87 percentage points, with a 95% paired interval of −17.34 to +20.83 points. The primary comparison leaves the direction uncertain. LayoutLMv3 had higher observed header F1 in both layout splits and higher line-item F1 on familiar layouts. It also used more CPU time and memory.

**RQ1. How accurately does the model extract across layouts?** LayoutLMv3 reached 49.82% header F1 and 34.08% line-item F1 on unseen layouts. On familiar layouts, it reached 52.53% header F1 and 35.35% line-item F1. The model's largest unseen header weakness was currency code, with 1 of 71 annotations matched. On unseen layouts, the line-item F1 difference was +15.89 points on the 72 eligible one-page invoices and −20.26 on the 11 eligible multi-page invoices. These slices are descriptive.

**RQ2. How does it compare with rules?** The model had higher recall and lower precision in all four comparisons below. It also recovered more exact text values, including 311 of 728 unseen line-item values compared with 152 of 728 for rules. Exact-text coverage uses all nonblank eligible gold values as the denominator. Matched-text accuracy uses officially matched gold values with nonblank text.

| Layout | Task | Rules precision / recall / F1 | Model precision / recall / F1 | Rules / model matched-text accuracy | Rules / model exact-text coverage |
| --- | --- | --- | --- | --- | --- |
| Unseen | KILE | 61.93% / 24.80% / 35.41% | 44.30% / 56.91% / 49.82% | 81.97% / 91.07% | 20.33% / 51.83% |
| Unseen | LIR | 63.08% / 24.18% / 34.96% | 26.48% / 47.80% / 34.08% | 86.36% / 89.37% | 20.88% / 42.72% |
| Familiar | KILE | 68.88% / 24.52% / 36.17% | 43.27% / 66.82% / 52.53% | 77.01% / 90.78% | 18.89% / 60.66% |
| Familiar | LIR | 60.00% / 15.81% / 25.02% | 27.88% / 48.29% / 35.35% | 58.21% / 89.09% | 9.20% / 43.02% |

**RQ3. What is the processing cost?** Cached-OCR p95 was 2.287 s per primary invoice for LayoutLMv3 and 7.96 ms for rules. The highest process-tree working-set bounds were 1.36 GiB and 48.9 MiB, respectively. The model's 300 CPU training updates took 15 min 45 s with a 4.62 GiB peak working set. All 1,040 inference attempts completed without errors. Live-OCR end-to-end time and monetary compute spend have no recorded values.

## Line-item error patterns

| Observation | Unseen layouts | Familiar layouts |
| --- | ---: | ---: |
| Eligible invoices with zero LIR predictions, rules / model | 62 / 0 of 83 | 172 / 1 of 221 |
| Model line-item false positives, all fields | 966 | 3,177 |
| Model false positives for description and gross amount, combined | 761 | 2,497 |
| Additional model matches with official row constraint removed | 4 | 37 |
| Invoices with more model matches after removing the row constraint | 2 | 12 |
| Model description misses with multiple predicted fragments inside the gold footprint | 10 | 42 |
| Of those misses, cases where the fragment union covered the gold footprint | 4 | 13 |
| Model predictions of unit price and amount on a shared footprint | 112 footprints | 360 footprints |

- **Missed fields.** Rules often completed successfully while emitting zero line-item predictions. The model emitted line items more often, with most false positives in descriptions and gross amounts. On unseen layouts, 94 of the model's 128 description misses overlapped a same-label prediction in pseudo-character centres (PCCs). For missed quantity and unit price, 92 of 107 and 108 of 108 respectively had zero same-label PCC overlap. Overlap identifies where localization is incomplete or includes extra content. The counts alone cannot diagnose an OCR error, label error, or omitted prediction.
- **Row assignment.** The row-free diagnostic keeps the exact DocILE PCC threshold and ignores row grouping. Model matches increased from 348 to 352 on unseen layouts and from 1,228 to 1,265 on familiar layouts. On the 11 unseen multi-page invoices, the model had 114 matches both with and without row grouping. That slice's F1 gap therefore has no net match recovery under this diagnostic. Rules had zero net increase on either split.
- **Duplicate footprints and repeated text.** Neither method emitted a repeated same-label, nonempty PCC footprint in the scored LIR predictions. Identical normalized descriptions at distinct locations occurred in 23 unseen and 142 familiar model groups, compared with 4 and 13 for rules. Unit price and amount co-location is a separate cross-label pattern. Those two labels can share a value or location, so the counts alone cannot establish mislabeling.
- **Window boundaries and fragmented descriptions.** Of nine unseen gold descriptions whose aligned OCR words crossed window ownership, the model matched none. It matched one of 18 in the familiar split. For descriptions with aligned words under one owner, it matched 96 of 214 and 411 of 990, respectively. Eight of nine unseen and 17 of 18 familiar cross-owner descriptions also had nonconsecutive OCR indices. These small, descriptive groups combine window exposure and reading-order complexity. The earlier tuning replay found that shifting overlap recovered none of the four investigated misses, and even annotation-derived tags split those descriptions. The reserved comparison identifies where failures cluster. It does not establish a window-only cause. [MODEL-04 boundary diagnosis](MODEL_BOUNDARY_TROUBLESHOOTING.md)
- **Processing failures.** The first scored attempts and the primary repeats had zero partial jobs, timeouts, or other recorded processing failures. This separates successful jobs with missed fields from execution failures.

The results describe the selected DocILE label set, the frozen checkpoint and cutoffs, and this CPU and cached-OCR configuration. Subgroup differences and the row-free diagnostic are descriptive. The experiment leaves open how the methods perform on live OCR, other checkpoints, and invoices outside this workload.

## Reproduce the diagnostics

Run from the repository root in PowerShell after EVAL-02 scoring and EVAL-03 analysis. The first command reconstructs ownership from cached OCR with the frozen tokenizer. The second reads saved matchings and cached snapped OCR. Neither command runs model inference.

```powershell
$run = '.local-runs/eval02/reserved-v1'
.\.venv-data02\Scripts\python.exe -m research.evaluation.eval04_ownership --run-dir $run
.\.venv-data05\Scripts\python.exe -m research.evaluation.analyze_eval04 --run-dir $run
.\.venv-data05\Scripts\python.exe -m unittest discover -s tests -p test_eval04.py -v
```

Outputs are `analysis/eval04-ownership.json` and `analysis/eval04.json` inside the private run directory. The latter includes breakdowns by field and deterministic private example IDs for review. Only aggregate results appear in this guide.
