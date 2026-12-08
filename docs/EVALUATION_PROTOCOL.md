# DATA-05 scoring and measurement protocol

Draft for review before final evaluation.

Compare the OCR/rules baseline with fine-tuned LayoutLMv3 on the same DocILE invoices and cached OCR. The main question is whether LayoutLMv3 improves line-item recognition on layouts absent from fitting and tuning. The primary result is the paired difference in restricted-label LIR micro-F1, calculated as LayoutLMv3 minus the baseline.

## Workload and labels

- Use the DATA-04 frozen primary set of 91 unseen-layout invoices and report the 247 familiar-layout invoices as a separate secondary set. Record the archive, manifest and OCR fingerprints. Keep all 12 pilot invoices in fitting. Use the 527 tuning invoices for model selection, thresholds, and development checks. [DATA-04 run guide](progress/DATA-04.md)
- Both methods consume the same cached OCR words and original geometry. Record the OCR revision and input hash per document. LayoutLMv3 also receives rendered page images. Score one-page invoices and invoices with two or more pages as descriptive slices, using actual page counts from the frozen workload. Keep upload format checks and synthetic long-document stress tests outside this comparison. [Shared OCR loader](../research/data/shared_ocr.py)
- Use all frozen documents for header scoring. For LIR, include a document only when its gold annotations contain at least one selected LIR field. Apply that rule once in the scoring stage and give both methods the same task-specific document list. Report the resulting counts, including documents excluded by this rule. Preserve verified absent fields as absent under the scorer's rules and never fill a missing amount or quantity with zero.

The label scope uses documented invoice concepts and fitting/tuning coverage. Counts below are documents with at least one annotation for that field, out of 2,985 fitting and 527 tuning invoices. The proposed LIR task has at least one selected annotation in 2,728 fitting and 490 tuning invoices.

| Task | DocILE field | Fitting | Tuning |
| --- | --- | ---: | ---: |
| LIR | `line_item_description` | 2,369 | 455 |
| LIR | `line_item_quantity` | 1,272 | 206 |
| LIR | `line_item_unit_price_gross` | 1,128 | 130 |
| LIR | `line_item_amount_gross` | 1,900 | 340 |
| KILE | `document_id` | 2,677 | 490 |
| KILE | `vendor_name` | 2,591 | 487 |
| KILE | `date_issue` | 2,839 | 514 |
| KILE | `amount_total_gross` | 2,831 | 506 |
| KILE | `amount_due` | 2,856 | 506 |
| KILE | `currency_code_amount_due` | 2,031 | 415 |

Keep gross amounts distinct from net amounts, and keep invoice total distinct from outstanding amount. Score the two methods on the same restricted field lists. Use the study-specific label scope and workload when naming any published score. [Field mapping](FIELD_MAPPING.md)

## Matching and metrics

Use `docile-benchmark==0.3.5` with its default localization threshold of `1.0` over pseudo-character-centre sets. Filter both gold fields and predictions to the agreed labels **before** calling the matching functions, so fields outside the study cannot influence row assignment. Use zero-based pages and original page-relative boxes. Leave the official LIR row matching in place. Renumbering a whole predicted row preserves its grouping, but moving only one of its fields can change the score. Use cached snapped OCR for the scorer's pseudo-character centres as supplied by DocILE. Confirm cache completeness before final scoring and record any required regeneration for both methods. [DocILE package release](https://pypi.org/project/docile-benchmark/0.3.5/) · [Official task definitions](https://rrc.cvc.uab.es/?ch=26&com=tasks)

Export only original terminal predictions through the DATA-03 adapter. Keep document IDs, row IDs, text, boxes, and scores intact. Use operating thresholds selected on tuning, with one retained prediction set per method. Set `use_only_for_ap=false` for submitted predictions. Compute AP over that same set. Keep a deterministic tie order and record each method's ranking rule and threshold. [Extraction adapter](../contracts/docile_adapter.py)

| Result | Calculation |
| --- | --- |
| Primary | Restricted-label LIR micro-F1 on the unseen-layout LIR subset, with micro-precision, micro-recall and TP/FP/FN counts |
| Header | Restricted-label KILE AP and micro-F1 on unseen layouts, with per-field coverage and TP/FP/FN |
| Familiar layouts | Same LIR and KILE metrics on the corresponding familiar-layout subsets |
| Text values | Normalized accuracy on localized fields and end-to-end exact-value coverage, each broken out by task and field |
| Reliability | Completed, partial, failed and unsupported counts, with timeout, resource-limit and other error codes |

Micro-F1 is `2 × TP / (2 × TP + FP + FN)` after summing counts across documents. Report no eligible support as unavailable. If the whole task produces an empty prediction set while gold support exists, record zero TP and FP, all gold as FN, and F1 zero. The DocILE dataset-level entry point can omit an entirely empty task, so the study runner needs an explicit check for that case. [Official evaluator](https://github.com/rossumai/docile/blob/main/docile/evaluation/evaluate.py)

### Text values and failed documents

For text comparison only, apply Unicode NFC, trim leading and trailing whitespace, and collapse internal whitespace runs to a single space. Case-fold vendor names and descriptions, uppercase currency codes, and preserve case, punctuation, and leading zeros in invoice IDs. Compare dates, quantities, and money as normalized strings at this stage. For example, `1,200.00` and `1200.00` remain different. This avoids choosing a locale or dropping a symbol during evaluation. Keep original text in the exported record.

Use the scorer's existing pairs for text metrics. The matched-field denominator is the number of matched gold fields with nonblank gold text. The end-to-end denominator is all eligible gold fields with nonblank text, including fields missed on failed pages. A null or blank prediction for a nonblank value is incorrect. Report raw counts and show a zero denominator as unavailable.

Keep every eligible document in both methods' prediction maps. A failed, unsupported, timed-out, or resource-killed job has an empty prediction list, so its annotated targets count as misses. A partial job contributes predictions only from completed pages. A completed job with no fields also contributes an empty list. Record processing statuses and error counts separately from extraction scores. Use the first attempt for scoring and timing. If an infrastructure error invalidates a whole run, retain it in the log and rerun both methods under the same conditions.

## Paired uncertainty

Compute a 95% percentile interval for the primary F1 difference using 10,000 paired document-bootstrap replicates with Python `random.Random(20261208)`. Start with sorted LIR-eligible primary document IDs. In each replicate, draw as many document indices as there are eligible documents, with replacement, and reuse the exact draw for both methods. Sum each method's per-document TP, FP, and FN with multiplicity and recompute micro-F1 before subtracting. Use linearly interpolated 2.5th and 97.5th percentiles of the sorted differences. Report the observed difference in percentage points, the interval, eligible document count, and seed. An interval spanning zero leaves the direction uncertain. Keep layout and page-count slice comparisons descriptive.

## Resource measurement and budgets

| Measurement | Boundary |
| --- | --- |
| Cached-OCR extraction | Time from opening cached OCR and source pages through emission of raw predictions. Include method-specific rendering, tokenization, inference, chunk aggregation and grouping where used. |
| Shared validation and serialization | Time contract validation and JSON serialization separately on the emitted record. |
| End-to-end | When the shared live OCR pipeline is available, measure PDF ingestion, OCR, extraction, validation, and serialization together. Record OCR time separately. Leave this result unavailable until both methods can use the same live OCR. |
| Memory and startup | Use a new worker per method and repeat. Record process peak working set, cold startup wall time, CPU threads and runtime versions. Account for child workers if used. Report accelerator peak memory separately for GPU runs. |
| Training cost | Retain device, peak host and accelerator memory, wall time, optimizer steps, checkpoint, and actual compute spend, if any. |

Use batch size one, a single inference worker and at most four CPU threads for both methods on the same Windows host. Use a fixed warm-up of five fitting invoices for each fresh worker, then run the full frozen primary workload three times in identical document-ID order. Time with a monotonic clock. Report pooled p50 and p95 over completed repetitions, attempt and failure counts across the whole workload, and the peak memory for each repetition. Include partial jobs in failure-rate reporting. Record the provisional limits of 120 seconds per cached-OCR document, 180 seconds for worker startup and 6 GiB for process-tree working set. Log limit breaches as failures. For model development, use a provisional cap of four hours per training run on the available device and obtain the device-specific memory cap from a fitting-only measurement before training. Confirm the equipment and limits on development inputs at EVAL-01.

## Verify the scorer on fictional invoices

From the repository root in PowerShell, create a separate scoring environment if it does not already exist:

```powershell
py -3.14 -m venv .venv-data05
.\.venv-data05\Scripts\python.exe -m pip install docile-benchmark==0.3.5 -r requirements-contracts.lock
```

If VS Code reports an unresolved `docile.dataset` import, run **Python: Select Interpreter** in the Command Palette and choose `.venv-data05\Scripts\python.exe` for the repository folder. [VS Code Python environments](https://code.visualstudio.com/docs/python/environments#_select-an-environment)

Run the check:

```powershell
.\.venv-data05\Scripts\python.exe -m research.evaluation.check_docile_scorer
```

Expect LIR F1 of 1.0 for correct rows and renumbered rows, 0.5 when the quantities are assigned to the wrong rows, and 0.0 for a failed extraction. The wrong-text case preserves localization F1 of 1.0 and yields 0.75 when the official exact-text comparison is enabled. The fixture uses synthetic character positions and requires no archive or model weights. [Fictional scorer check](../research/evaluation/check_docile_scorer.py)

## Before final scoring

Confirm the target labels, tuning thresholds, environment lock, model checkpoint, baseline revision, OCR configuration, workload and resource limits at EVAL-01. Verify the fictional scoring check and the evaluator's empty, partial and wrong-row handling. Retain private raw predictions, per-document counts and runtime logs. The reserved field labels and extraction scores remain outside DATA-05 development and validation.
