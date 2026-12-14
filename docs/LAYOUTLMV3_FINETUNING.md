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

## Amount-column experiment

Add `-ResolveAmountColumns` to the LayoutLMv3 comparison command to run the experimental resolver. It uses recognized table headings and predicted source boxes to remove a competing unit-price span when there is exactly one predicted total in the same OCR row's total column. It skips ambiguous column assignments, currency-labeled headings, and footer rows. The production extractor and original model predictions are unchanged.

| Development invoice | Model mean line-item F1 without resolver | With resolver | Rows with conflicts resolved |
| --- | ---: | ---: | ---: |
| Clean US invoice | 0.00 | 0.86 | 3 |
| Three-page GB invoice | 0.05 | 0.31 | 35 |
| Mild perspective photo | 0.00 | 0.00 | 1 |
| Three-invoice mean | 0.017 | 0.390 | 39 |

The model checkpoint and header results were unchanged. On the photo, the correct line amounts were `2,539.08`, `3,835.25`, `2,167.62`, and `2,790.76`. The model's total-column spans contained `539,08`, `835,25`, `167,62`, and `790,76`. This points to incomplete amount spans, a different failure from competing columns. The three cases informed the resolver and are development evidence. Run it against the wider corpus and a fresh holdout before changing the worker.

A second six-invoice development check compared the same model checkpoint and manifest. Mean line-item F1 rose from 0.000 to 0.368. Four invoices improved. The dual-currency invoice and the moderate-perspective photo stayed at zero. All six exported successfully.

Run the full corpus from the app repository in PowerShell:

```powershell
.\tools\invoice_benchmark\run_ipp_comparison.ps1 -BenchmarkRepo 'C:\Users\dilee\dilee_repos\tesseract_01\invoice-extraction-benchmark' -Pipeline layoutlmv3 -ResolveAmountColumns
```

The previous full LayoutLMv3 baseline took about 6 minutes and 19 seconds before scoring. This experiment checks OCR geometry again, so allow extra time. Compare its reports with the unmodified LayoutLMv3 and OCR + rules runs using the same manifest. The optional `-AuditAmounts` report is useful for a handful of cases and is not needed to score the full comparison.

### Full corpus results

The full run exported all 181 documents using the same 600-update checkpoint, Tesseract version, and input manifest as the unmodified LayoutLMv3 baseline. Its mean line-item F1 rose from **11.0% to 38.9%** on the 179 eligible invoices. In the paired scores, 83 invoices improved, 96 tied, and none declined. Three invoices had all line items correct. Key-header accuracy stayed at **25.7%**.

The resolver selected a total-column span in **709 rows across 127 invoices**. Rows with no usable amount fell from **1,200 to 586** out of 1,542 exported rows. The strongest category gain was on clean invoices, from 13.5% to 63.6% mean line-item F1. Photos improved from 8.8% to 30.8%, below the app rules result of 45.0% for the same photos. App OCR + rules remains the corpus reference at **74.2%** overall. The resolver stays a benchmark option while we prepare a fresh holdout.

## Candidate training and evaluation

1. Inspect rows with competing model amounts. Check whether unit prices and line totals were given the same label before deciding what to change in row assembly.
2. Add source-box annotations for due date, subtotal, and tax. Confirm final line amounts are distinguished from unit prices and alternate-currency values. Check OCR word alignment and label coverage before training.
3. Use matching Tesseract words and page images for candidate training and evaluation. Keep layout families and variants of the same invoice together when splitting data. Use the inspected 181 invoices for development checks.
4. Freeze a fresh holdout before tuning. Run app OCR + rules, the fine-tuned checkpoint, and the checkpoint with app recovery helpers on identical inputs. Report header accuracy, mean line-item F1, complete rows, and failure counts. Compare the paired results against the current app on that holdout.
