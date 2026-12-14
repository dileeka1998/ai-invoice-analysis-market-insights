# LayoutLMv3 follow-up

The current app benchmark uses 181 synthetic invoices. App OCR + rules reached **65.0% key-header accuracy** and **74.2% mean line-item F1**. The 600-update LayoutLMv3 app pipeline reached **25.7%** and **11.0%** on the same documents. Use those numbers as development references. The [DocILE study](EVALUATION_PROTOCOL.md) retains its own frozen methods, metrics, and test sets. [Application benchmark](INVOICE_EXTRACTION_COMPARISON.md)

## Trace missing line-item amounts

From the app repository, with the [LayoutLMv3 benchmark image](INVOICE_EXTRACTION_COMPARISON.md#run-the-same-corpus-through-layoutlmv3) built:

```powershell
.\tools\invoice_benchmark\run_ipp_comparison.ps1 -BenchmarkRepo 'C:\Users\dilee\dilee_repos\tesseract_01\invoice-extraction-benchmark' -Pipeline layoutlmv3 -AuditAmounts -DocumentId clean-us-clean-simple,multipage-3p-gb-4,photo-perspective-mild
```

The additional report is `app-predictions-amount-audit.json` in the run folder. It records the corpus manifest and checkpoint fingerprints and verifies that the audit OCR matches the inference input. The trace checks for a known amount anywhere in the document, model line-item fields, and exported rows. Repeated values can satisfy several traces, so the audit cannot establish that an amount belongs to the right row. Use the regular scorer for description-and-amount matching.

| Development invoice | Expected rows | Amount in export | Amount in model rows, absent in export | Amount in OCR, absent in model rows | Amount absent in OCR |
| --- | ---: | ---: | ---: | ---: | ---: |
| Clean US invoice | 3 | 0 | 3 | 0 | 0 |
| Three-page GB invoice | 36 | 5 | 31 | 0 | 0 |
| Mild perspective photo | 4 | 0 | 0 | 4 | 0 |

All 34 expected amounts that appeared in model rows but disappeared from the export also appeared in rows with competing amount predictions. None of the model amount fields on these three cases failed numeric parsing. For the photo, OCR exposed all four expected amounts but the model did not emit any of them as usable line-item amounts. This sample identifies two failure modes to investigate. It does not estimate how common they are across the corpus.

## Candidate training and evaluation

1. Inspect rows with competing model amounts. Check whether unit prices and line totals were given the same label before deciding what to change in row assembly.
2. Add source-box annotations for due date, subtotal, and tax. Confirm final line amounts are distinguished from unit prices and alternate-currency values. Check OCR word alignment and label coverage before training.
3. Use matching Tesseract words and page images for candidate training and evaluation. Keep layout families and variants of the same invoice together when splitting data. Use the inspected 181 invoices for development checks.
4. Freeze a fresh holdout before tuning. Run app OCR + rules, the fine-tuned checkpoint, and the checkpoint with app recovery helpers on identical inputs. Report header accuracy, mean line-item F1, complete rows, and failure counts. Compare the paired results against the current app on that holdout.
