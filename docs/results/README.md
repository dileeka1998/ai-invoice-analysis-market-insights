# Invoice extraction results

Start with the comparison that matches your question. Each report links to the run instructions and identifies the documents, field scope, and scoring method used.

| Results | What they measure |
| --- | --- |
| [Local DocILE experiments](local/docile.md) | Checkpoint selection, the frozen local comparison, the 600-update replay, and the development failure audit |
| [Local application benchmarks](local/application.md) | Exact line items and cell values from app OCR, PDF text recovery, Paddle, and the LayoutLMv3 quantity-suggestion trial |
| [Official DocILE blind test](official-docile/README.md) | Portal-scored LIR for OCR + rules and the frozen 600-update LayoutLMv3 model on 1,000 separate test documents |

The official zero-shot result is **29.96% line-item F1 for LayoutLMv3 versus 7.17% for OCR + rules**, a gain of **22.79 percentage points**. The local retrospective result is **36.22% versus 34.96%** under the project's restricted-label protocol. Each comparison uses its own baseline and test population.

## How to read the metrics

| Metric | Meaning |
| --- | --- |
| **LIR** | Line Item Recognition. A DocILE field must have the right type and source location and belong to the correct matched item. |
| **KILE** | Key Information Localization and Extraction. It scores field type and source location for the selected header fields. |
| **TP, FP, FN** | True positives are matched predictions. False positives are unmatched predictions. False negatives are annotated fields the method missed. |
| **Precision** | TP divided by TP + FP. Of the predicted fields, how many matched? |
| **Recall** | TP divided by TP + FN. Of the annotated fields, how many did the method find? |
| **Micro-F1** | The harmonic mean of precision and recall, computed as `2 × TP / (2 × TP + FP + FN)` after pooling counts across eligible documents. It gives each field equal weight. |
| **AP** | Average precision summarizes how well confidence scores rank correct fields across the precision–recall curve. |
| **Percentage-point change** | Subtract the baseline percentage from the candidate percentage. For example, 29.96% minus 7.17% is 22.79 points. |
| **Paired 95% interval** | A range for the F1 difference estimated by resampling the same invoices for both methods. An interval spanning zero leaves the direction uncertain. |
| **Exact row** | In the application benchmark, a row matches its description and every annotated cell under the benchmark's text and number normalization rules. |
| **Exact-text coverage** | In local DocILE runs, the share of annotated nonblank values recovered with matching location and normalized text. |
| **Elapsed time and p95** | Elapsed time is duration for the stated stage. A p95 is the time at or below which 95% of measured runs finish. |

The main DocILE LIR result scores localization and row membership. The application exact-row metric tests extracted values. Use the named metric and cohort when quoting either result. [DocILE task definitions](https://rrc.cvc.uab.es/?ch=26&com=tasks) · [Project scoring protocol](../EVALUATION_PROTOCOL.md)

Public documentation contains aggregate results. Original invoices, checkpoints, per-document predictions, and saved portal records remain in their existing Git-ignored `.local-data/` and `.local-runs/` locations. Automated unit tests continue to run from their existing suite directories.
