# EVAL-02 Reserved DocILE extraction comparison

[Stage index](progress/README.md) | [EVAL-01 freeze](EVALUATION_FREEZE.md) | [Evaluation protocol](EVALUATION_PROTOCOL.md)

Compare BASE-02 OCR rules and the frozen 300-update MODEL-04 LayoutLMv3 checkpoint on the 91 unseen-layout invoices and 247 familiar-layout invoices. The scoring report keeps the two workloads separate. The primary accuracy result is the unseen-layout LIR micro-F1 difference in percentage points, calculated as LayoutLMv3 minus OCR rules. KILE, LIR, and exact-text results retain their own denominators. The paired bootstrap interval belongs to EVAL-03.

## Verify and smoke test

Run the commands from the repository root in PowerShell. The short smoke check runs both methods on two fitting invoices after five fitting warm-ups per worker. It prints the path to the private run directory. Pass that path to the scoring command for an end-to-end check.

```powershell
.\.venv-data05\Scripts\python.exe -m research.evaluation.freeze_experiment verify
.\.venv-data05\Scripts\python.exe -m unittest discover -s tests -p test_eval02.py -v
.\.venv-data02\Scripts\python.exe -m research.evaluation.run_eval02 smoke
$smokeRun = '.local-runs/eval02/<smoke-run-from-console>'
.\.venv-data05\Scripts\python.exe -m research.evaluation.score_eval02 --run-dir $smokeRun
```

The implementation check scored both fitting invoices for each method. All four raw prediction sets matched their existing frozen inference paths exactly. The test suite also checks a worker failure, a partial invoice with one missing page, and incorrect line-item grouping.

## Run the reserved evaluation

Start this run manually on the frozen Windows CPU host after the smoke check. Keep the machine otherwise available. Both methods run in a single worker at a time with the same sorted IDs and five fitting warm-ups per worker. The primary workload runs three times per method. The secondary workload runs once per method. Results use each method's first repetition for each split. The repeat runs contribute to timing and reliability. A GPU is unnecessary for this CPU protocol.

```powershell
$run = '.local-runs/eval02/reserved-v1'
.\.venv-data02\Scripts\python.exe -m research.evaluation.run_eval02 reserved
if ($LASTEXITCODE -eq 0) {
    .\.venv-data05\Scripts\python.exe -m research.evaluation.score_eval02 --run-dir $run
}
```

A document timeout, worker exit, or working-set breach records an empty failed attempt. The next document gets a fresh, warmed worker. A page extraction error can return a partial result with fields from completed pages. A startup or warm-up failure halts the batch and retains private logs. Worker startup and document deadlines are enforced by the parent process. The working-set figure is a conservative process-tree bound formed by summing individual peak working sets for processes observed together. This includes the Windows virtual-environment launcher and Python child. The timing summary pools successful primary extraction times and reports nearest-rank p50 and p95. The extraction timing covers reading frozen inputs and emitting predictions before contract validation and JSON serialization.

Each final inference run writes to the single reserved directory. If scoring fails after inference completes, fix the scoring environment or input issue and rerun only scoring against the completed run. If infrastructure invalidates a whole inference run, preserve the directory and logs under a distinct private name before restarting both methods. The scoring command checks completeness and refuses to overwrite an existing scoring result.

## Private artifacts

| Path under the run directory | Contents |
| --- | --- |
| `plan.json` | Workload order, frozen manifest fingerprint, runner fingerprints, method settings, and budgets |
| `<split>/<repeat>/<method>/extractions/` | Original contract records for every attempted invoice |
| `<split>/<repeat>/<method>/runtime.jsonl` | Startup, warm-up, per-invoice resource and outcome records, alongside worker stderr logs |
| `scoring/summary.json` | Per-split KILE and LIR results, exact-text metrics, LIR difference, and primary timing |
| `scoring/<split>/<method>/` | Official DocILE inputs and matchings, paired per-document counts, reliability and page-count slices |

The scorer applies the frozen confidence cutoffs to a view of the raw records. It uses the pinned DocILE matcher, includes failures in the applicable denominators, and applies the same gold LIR eligibility rule to both methods. Predictions, matchings, and other document-level artifacts stay under the ignored run directory.

## First reserved run

Both methods completed all 1,040 inference attempts without errors. Within each method, the three primary repetitions emitted identical predictions. The table reports first-attempt results.

| Layout | Task | Eligible invoices | Rules micro-F1 | LayoutLMv3 micro-F1 | Model minus rules |
| --- | --- | ---: | ---: | ---: | ---: |
| Unseen | LIR line items | 83 | 34.96% | 34.08% | −0.87 pp |
| Unseen | KILE headers | 91 | 35.41% | 49.82% | +14.41 pp |
| Familiar | LIR line items | 221 | 25.02% | 35.35% | +10.32 pp |
| Familiar | KILE headers | 247 | 36.17% | 52.53% | +16.36 pp |

On unseen layouts, LayoutLMv3 matched 348 line-item fields and produced 966 false positives. The rules matched 176 fields and produced 103 false positives. Exact line-item text coverage was 311 of 728 annotated values for LayoutLMv3 and 152 of 728 for the rules. On familiar layouts, the respective exact-text counts were 1,094 and 234 of 2,543. The paired uncertainty interval for unseen-layout LIR is an EVAL-03 result.

The pooled primary cached-OCR p50 and p95 were 3.44 ms and 7.96 ms for rules, and 0.783 s and 2.287 s for LayoutLMv3. Each method contributed 273 completed primary attempts. The highest recorded process-tree working-set bounds were 48.9 MiB for rules and 1.36 GiB for LayoutLMv3.
