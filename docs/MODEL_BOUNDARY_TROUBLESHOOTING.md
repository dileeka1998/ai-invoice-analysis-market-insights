# MODEL-04 Boundary description troubleshooting

[MODEL-04 reconciliation](MODEL_RECONCILIATION.md) | [EVAL-01 freeze](EVALUATION_FREEZE.md)

## Window and decoder checks

The two targeted tuning invoices contained four annotated descriptions that straddled window ownership boundaries. Using the same MODEL-02 300-update checkpoint, the 64-token replay reproduced the saved MODEL-04 predictions. Changing the overlap to 32, 96, 128, 192, or 256 tokens recovered none of the four. Three descriptions had all their words assigned to a single owner in at least one replay.

For each description, the annotated words were interleaved with other words in stored OCR order. The existing BIO decoder split even annotation-derived tags into two spans. Joining the two annotation-derived boxes covered exactly the annotated pseudo-character centres in each case. Real predictions also omitted words or included extra words. Selecting only predicted fragments inside each annotation gave combined PCC IoUs of 0.972, 0.980, 0.000, and 0.281. The official check uses an IoU threshold of 1.0. The annotation-based checks help isolate the failure and are used only for diagnosis.

## Geometry candidate

The development post-processor tries one pair of single-line description fragments at a time. It requires a same-page price or amount to the right of an anchor fragment. It considers nearby fragments on the same visual line or immediately adjacent wrapped lines with aligned left edges. A donor from another row must be that row's only field. The joined box must contain exactly the original fragments' OCR word centres. Ambiguous pairings and identical fragment text are skipped. The anchor keeps its row ID, the minimum fragment confidence, and the contributing window IDs.

| Tuning sample | Joins | Description LIR matches gained / lost | Repeated prediction pairs lost / original | LIR micro-F1 before / after |
| --- | ---: | ---: | ---: | ---: |
| 2 targeted invoices | 2 | 0 / 3 | 0 / 1 | 26.20% / 23.79% |
| 8 shape-sample invoices | 0 | 0 / 0 | 0 / 94 | 46.40% / 46.40% |
| 48 cutoff-sample invoices | 6 | 0 / 7 | 5 / 105 | 42.61% / 41.78% |

All four targeted boundary descriptions remained unmatched both with and without DocILE row assignment. On the 48-invoice sample, exact description text on matched rows fell from 60 to 55 annotations. The repeated-pair metric tracks predicted repetitions across rows. The official gold description counts measure the separate effect on correctly localized and assigned fields. Sample totals are reported separately because the saved runs can share invoices.

The geometry candidate stays in the development check. The EVAL-01 manifest still verifies and its MODEL-04 configuration is the one to use for EVAL-02. If a later model version revisits this failure, the evidence points to using table geometry when forming BIO spans and separating cell assignment from OCR reading order.

## Reproduce on saved tuning runs

Use PowerShell from the repository root and the DATA-05 scoring environment. Pass a previously generated reconciled MODEL-04 tuning run with 64-token overlap. The check reads saved predictions and cached OCR, validates both records against the extraction contract, and prints aggregate counts. It requires no model load or GPU.

```powershell
$run = '.local-runs/model04/<saved-reconciled-tuning-run>'
.\.venv-data05\Scripts\python.exe -m research.evaluation.check_description_cells --window-run $run --lir-cutoff 0
.\.venv-data05\Scripts\python.exe -m unittest discover -s tests -p test_description_cells.py -v
.\.venv-data05\Scripts\python.exe -m research.evaluation.freeze_experiment verify
```

For the original two-invoice sample, append `--boundary-replay .local-data/qa/model04/boundary-diagnosis/replay.json` if you have the private replay file. The replay and scoring logs belong in the ignored local evidence directory. All comparisons use tuning invoices. EVAL-02 opens the reserved invoices.
