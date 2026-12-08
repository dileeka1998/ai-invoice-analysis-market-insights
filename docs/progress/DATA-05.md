# DATA-05 Scoring protocol and DocILE scorer check

[Stage index](README.md) | [Project README](../../README.md)

DATA-05 defines how the OCR/rules baseline and LayoutLMv3 will be compared. The draft specifies line-item micro-F1 on unseen layouts as the primary result, with separate header, text-value, reliability, and resource measurements. It also defines field coverage, failure accounting, and a paired confidence interval. [Scoring and measurement protocol](../EVALUATION_PROTOCOL.md)

The implementation for this stage verifies that fictional extraction records reach the official DocILE LIR matcher correctly. The reserved evaluation has yet to run. Final tuning thresholds and resource limits remain subject to the EVAL-01 freeze.

## Set up the scoring environment

Run these commands in PowerShell from the repository root. The scorer check was verified with Python 3.14.5 and `docile-benchmark==0.3.5`.

If `.venv-data05` already exists with the dependencies installed, proceed to the checks. For a fresh checkout, run:

```powershell
py -3.14 -m venv .venv-data05
.\.venv-data05\Scripts\python.exe -m pip install docile-benchmark==0.3.5 -r requirements-contracts.lock
```

The installation needs package-index access. The checks below run without the DocILE dataset, a token, model weights, or a GPU.

If VS Code reports that `docile.dataset` cannot be resolved, open the Command Palette and run **Python: Select Interpreter**. For the repository folder, select the Python executable at `.venv-data05\Scripts\python.exe`. [VS Code Python environments](https://code.visualstudio.com/docs/python/environments#_select-an-environment)

## Run the checks

```powershell
.\.venv-data05\Scripts\python.exe -m pip check
.\.venv-data05\Scripts\python.exe -m research.evaluation.check_docile_scorer
.\.venv-data05\Scripts\python.exe -m unittest discover -s tests
```

The dependency check reports `No broken requirements found.` The repository test suite passed 95 tests when DATA-05 was verified. The separate scorer check prints one JSON object containing six cases. [Fictional scorer check](../../research/evaluation/check_docile_scorer.py)

| JSON case | True positives | False positives | False negatives | F1 |
| --- | ---: | ---: | ---: | ---: |
| `correct` | 4 | 0 | 0 | 1.00 |
| `renumbered_rows` | 4 | 0 | 0 | 1.00 |
| `wrong_row` | 2 | 2 | 2 | 0.50 |
| `wrong_text_localization` | 4 | 0 | 0 | 1.00 |
| `wrong_text_exact` | 3 | 1 | 1 | 0.75 |
| `failed_empty` | 0 | 0 | 4 | 0.00 |

The wrong-row case keeps the boxes in place and swaps which row owns each quantity. The wrong-text cases demonstrate how the official matcher separates localization from exact text comparison. The protocol's normalized text metric and paired bootstrap will be applied by the study evaluation runner. These fixture scores establish the scorer behavior on controlled cases.
