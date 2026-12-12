# EVAL-01 Freeze the invoice extraction experiment

[Stage index](progress/README.md) | [Scoring and measurement protocol](EVALUATION_PROTOCOL.md)

The freeze records the two methods, the 300-update LayoutLMv3 checkpoint, the operating cutoffs, the input archive, the DATA-04 manifests, the scoring environments, and the source fingerprints. It checks the 91 primary unseen-layout IDs and 247 secondary familiar-layout IDs against the release lists. The archive check confirms that the corresponding PDF, OCR, and annotation members exist. EVAL-02 opens and scores those reserved invoices.

The rules baseline uses its BASE-02 operating point. The learned extractor uses MODEL-04 reconciliation with 512-token windows and 64 tokens of overlap. Its KILE and LIR probability cutoffs are selected independently from 0.00, 0.50, 0.60, 0.70, and 0.80 on the same 48 tuning invoices. The highest restricted-label micro-F1 wins. A tie goes to the lower cutoff. The cutoff is applied to the evaluation view, retaining original extraction records and surviving row IDs. The four missed window-boundary descriptions from MODEL-04 remain a documented limitation. [BASE-02 run guide](LINE_ITEM_BASELINE.md) · [MODEL-04 evidence](MODEL_RECONCILIATION.md)

| LayoutLMv3 task | Tuning invoices scored | Selected cutoff | Tuning micro-F1 |
| --- | ---: | ---: | ---: |
| KILE headers | 48 | 0.80 | 59.88% |
| LIR line items | 45 | 0.00 | 42.61% |

The header cutoff reached the top of the predefined grid. The line-item operating point retains every decoded candidate for scoring. Three tuning invoices had no selected gold line-item fields.

## Verify the lock

Run from the repository root in PowerShell:

```powershell
.\.venv-data05\Scripts\python.exe -m research.evaluation.freeze_experiment verify
```

The verifier checks the local manifest checksum, checkpoint and archive hashes, workload membership and fingerprints, tuning evidence, tracked source contents, and both recorded Python environments. The manifest and SHA-256 sidecar are under `.local-data/docile/eval01-freeze-v1/`. They remain private. The freeze command refuses to overwrite this directory.

## Reproduce the development checks

Set `$modelRun` to the saved 300-update MODEL-02 run. Set `$windowRun` to the MODEL-04 output for the calibration sample, which combines the 40 MODEL-02 tuning invoices with eight long or multi-page MODEL-04 tuning invoices. Run both CPU checks as separate processes with the machine otherwise available.

```powershell
$preflight = '.local-runs/eval01/<new-preflight-directory>'
New-Item -ItemType Directory -Path $preflight
.\.venv-data02\Scripts\python.exe -m research.evaluation.measure_dev_resources --method rules |
    Set-Content -Encoding utf8 "$preflight/rules.json"
.\.venv-data02\Scripts\python.exe -m research.evaluation.measure_dev_resources --method model --run-dir $modelRun |
    Set-Content -Encoding utf8 "$preflight/model.json"
.\.venv-data05\Scripts\python.exe -m research.evaluation.tune_cutoffs --window-run $windowRun
```

The sweep creates `cutoff-sweep.json` inside the window run. If the freeze directory is absent, publish the verified configuration:

```powershell
.\.venv-data05\Scripts\python.exe -m research.evaluation.freeze_experiment freeze `
    --model-run $modelRun --window-run $windowRun `
    --rules-report "$preflight/rules.json" --model-report "$preflight/model.json"
```

## Resource preflight

Both workers used the first five fitting-pilot invoices for warm-up and the remaining seven for measurement. The preflight reports method initialization inside the worker and peak process working set. The evaluation protocol calls for separate external startup timing during EVAL-02.

| Method | Slowest measured invoice | Peak process working set |
| --- | ---: | ---: |
| OCR/rules | 0.022 s | 33.8 MiB |
| LayoutLMv3 | 3.15 s | 1.25 GiB |

The locked limits are 120 seconds per cached-OCR document, 180 seconds per worker startup, and 6 GiB of peak process-tree working set. The settings retain a single worker, up to four CPU threads, and three timing repetitions on the primary workload. EVAL-02 applies the locked rules for partial results, failures, and paired scoring.
