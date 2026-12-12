# EVAL-03 Paired uncertainty and CPU resource results

[Stage index](progress/README.md) | [EVAL-02 reserved evaluation](RESERVED_EXTRACTION_EVALUATION.md) | [Frozen protocol](EVALUATION_PROTOCOL.md)

## Primary result

On 83 LIR-eligible unseen-layout invoices, rules scored 34.96% micro-F1 and LayoutLMv3 scored 34.08%. The observed difference was **−0.87 percentage points**, with a **95% paired bootstrap interval of −17.34 to +20.83 points**. The interval spans zero, so the primary comparison leaves the direction uncertain.

The analysis uses 10,000 document resamples with seed `20261208`. Each resample draws 83 invoices with replacement from sorted eligible IDs and applies the same draw to both methods. It sums TP, FP, and FN across sampled invoices, recalculates micro-F1 for each method, and subtracts rules from LayoutLMv3. The interval uses linearly interpolated 2.5th and 97.5th percentiles. The input counts came from the first scored attempts in EVAL-02.

## Descriptive differences

The page-count differences are descriptive. The unseen multi-page slice contains 11 eligible invoices. The private report also includes header results overall and by page count.

| Layout and page count | LIR invoices | Rules micro-F1 | LayoutLMv3 micro-F1 | Model minus rules |
| --- | ---: | ---: | ---: | ---: |
| Unseen, one page | 72 | 19.81% | 35.70% | +15.89 pp |
| Unseen, multiple pages | 11 | 51.45% | 31.19% | −20.26 pp |
| Familiar, all | 221 | 25.02% | 35.35% | +10.32 pp |
| Familiar, one page | 185 | 29.91% | 40.70% | +10.78 pp |
| Familiar, multiple pages | 36 | 15.97% | 26.37% | +10.40 pp |

## Inference and training resources

Inference used Windows build 26300 on an Intel CPU recorded as family 6, model 140, stepping 1, with eight logical processors. The frozen execution settings used one worker and four threads at most. Primary latency percentiles pool the 273 completed attempts per method across three repetitions.

| Primary workload measurement | Rules | LayoutLMv3 |
| --- | ---: | ---: |
| Cached-OCR extraction p50 | 3.44 ms | 0.783 s |
| Cached-OCR extraction p95 | 7.96 ms | 2.287 s |
| Validation and serialization p50 | 46.85 ms | 73.68 ms |
| Validation and serialization p95 | 56.37 ms | 120.17 ms |
| Cold worker startup, min–max | 0.252–0.407 s | 5.059–8.626 s |
| Highest process-tree working-set bound | 48.9 MiB | 1.36 GiB |
| Failed attempts | 0 of 273 | 0 of 273 |

The 247 familiar-layout attempts per method also completed without failure. The report retains startup and memory by primary repetition, and separates accumulated extraction time from accumulated attempt wall time. The cached-OCR timing excludes live OCR. Live-OCR end-to-end time and monetary compute spend have no recorded values.

The frozen LayoutLMv3 checkpoint used 300 CPU optimizer updates at batch size one with four threads. The training loop took **15 min 45 s** and the training process recorded a peak working set of **4.62 GiB**. Training duration covers fitting-data traversal and updates, with checkpoint writing outside that interval. The training log records the CPU device and threads. Hardware details above come from the inference run. The rules baseline requires no model training.

## Reproduce from EVAL-02 artifacts

Run from the repository root in PowerShell with the frozen DATA-05 environment.

```powershell
.\.venv-data05\Scripts\python.exe -m research.evaluation.analyze_eval03 --run-dir .local-runs/eval02/reserved-v1
.\.venv-data05\Scripts\python.exe -m unittest discover -s tests -p test_eval03.py -v
```

The analyzer verifies the freeze and run provenance, checks document pairing and gold support, and reproduces the EVAL-02 primary scores and timing. It writes aggregate results and input fingerprints to `.local-runs/eval02/reserved-v1/analysis/eval03.json`. It reads the saved records and logs without loading a model or opening reserved PDFs. An identical rerun verifies the existing report.
