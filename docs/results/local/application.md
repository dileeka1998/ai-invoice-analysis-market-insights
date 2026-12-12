# Local application extraction results

[Results index](../README.md) · [APP-04 benchmark and run instructions](../../INVOICE_EXTRACTION_COMPARISON.md)

These tests used the live worker on public synthetic invoices and two locally supplied JPEGs. The scorer checks exact descriptions and the annotated cells in each row. An unmatched prediction is counted as an extra row. The shaded JPEG regression and fresh synthetic PDF holdouts answer different questions and keep separate denominators.

## Paddle comparison

| Workload | Tesseract + rules | Standalone Paddle | Targeted Paddle fallback |
| --- | ---: | ---: | ---: |
| Nine regression invoices | 40/77 | 26/77 | 55/77 |
| Three-page invoice within regression | 14/35 | 26/35 | 29/35 |
| Original eight-invoice public holdout | 30/48 | — | 30/48 |
| Four additional multi-page controls | 44/186 | — | 44/186 |
| Fresh six-page invoice that triggered the fallback | 88/98 | — | 97/98 |

On the nine regression invoices, Tesseract matched **110/217 cells** and **12/46 header values**. Standalone Paddle matched **52/217 cells** and **16/46 header values**. CPU inference took **11.36 seconds** for Tesseract and **291.69 seconds** for standalone Paddle. The routed fallback took **136.68 seconds** including lazy model startup. It fired on the three-page regression case and extended 15 descriptions. Neither the eight original holdout invoices nor the four additional controls triggered the fallback. [Regression and routing details](../../INVOICE_EXTRACTION_COMPARISON.md#regression-results-on-cpu)

On the fresh six-page document, unmatched predictions fell from **20 to 1**. Inference rose from **5.17 to 191.10 seconds**. The fallback extended nine descriptions and removed ten carry-forward entries. It stays in the benchmark. [Continuation-page results](../../INVOICE_EXTRACTION_COMPARISON.md#additional-multi-page-cases)

## Recovery paths in the application

| Test or workload | Baseline exact rows | Recovery result |
| --- | ---: | ---: |
| Wrapped JPEG | — | 10/10 with numbered-table reread |
| Shaded JPEG | 0/11 | 11/11 with the contrast-guided OCR retry |
| Four-page selectable PDF | 0/58 | 52/58 with PDF text recovery |
| Five-page selectable PDF | 0/72 | 64/72 with PDF text recovery |
| Four local PDF development cases | 44/186 | 160/186 with PDF text recovery |
| Three fresh multi-page PDF holdout cases | 43/288 | 140/288 with PDF text recovery |
| Eight-page selectable PDF within that holdout | 0/110 | 97/110 with PDF text recovery |

The shaded-image retry matched **55/55 checked cells** on its development JPEG. A browser check confirmed it retained source highlights, and the ordinary wrapped JPEG and fax PNG followed the existing path. A separate shaded-table evaluation across unseen layouts is pending. [Numbered image table review](../../INVOICE_REVIEW.md#numbered-tables-on-shaded-image-uploads)

The native PDF recovery added **97** exact rows on the eight-page holdout document, with **13** unmatched predictions. The isolated recovery step took **73 ms** on that document. The other two holdout PDFs kept their existing rows. A browser test checked the recovered row label, source highlight, and correction persistence. [PDF benchmark](../../INVOICE_EXTRACTION_COMPARISON.md#recovering-empty-pdf-pages-from-selectable-text) · [PDF review workflow](../../INVOICE_REVIEW.md#rows-recovered-from-pdf-text)

The live Tesseract, Paddle, and app recovery results above use the application exact-row metric. Their DocILE zero-shot F1 scores remain unmeasured. The OCR + rules entry in the official test used DocILE-provided OCR.

## LayoutLMv3 quantity suggestions on app uploads

This offline trial used the frozen 600-update model and the quantity-only rule from the [DocILE replay](docile.md#quantity-only-replay-on-the-original-unseen-layouts). The app worker ran Tesseract 5.3.0 and its normal numbered-table, contrast, and PDF-text fallbacks. LayoutLMv3 used the same initial Tesseract words and rasterized pages, with the quantity rule running after model inference. The trial did not change the live worker or review screen.

The six fixed uploads covered a single-page PDF, a two-page PDF, a scanned PNG, a low-resolution JPEG photo, and the project's two private JPEG regression fixtures. The row answer keys contained 59 rows and 211 scored cells, including 51 quantities across the two PDFs and private JPEGs. The PDF quantities were transcribed from selectable source text in the pinned benchmark row order. The two other image cases had row answers without quantities.

| Extractor | Exact rows | Correct cells | Extra rows |
| --- | ---: | ---: | ---: |
| App OCR + rules and recovery | 45 / 59 | 173 / 211 | 10 |
| LayoutLMv3 on app OCR | 1 / 59 | 27 / 211 | 80 |
| LayoutLMv3 with quantity recovery | 1 / 59 | 28 / 211 | 80 |

The rule proposed two quantities, both on the two-page PDF. The automated scorer verified one and marked one unverified because the predicted row had multiple descriptions and amounts. A separate check of the source PDF confirmed both printed quantities. The app had already extracted both on the correct rows, so neither provided a new suggestion for the current app. The hybrid recovered one additional scored cell without completing a row. This small app benchmark gives no basis for replacing the app extraction path or adding the hybrid to review.

From the repository root, run with Docker Desktop open, the app worker image available locally, the pinned benchmark cache and private answer file present, and the two private JPEGs in Downloads. The run uses the existing `.venv-data02` and `.venv-data05` environments and the locally saved checkpoint.

```powershell
.\tools\invoice_benchmark\run_quantity_trial.ps1
```

Use `-PrivateDirectory` if the two JPEGs are stored elsewhere. The container runs with networking disabled and mounts the inputs read-only. Each invocation creates an ignored `.local-runs/invoice-benchmark/quantity-trial-*` directory containing `ocr.json`, `model.json`, and `report.json`. These files contain OCR and model values from the private fixtures.
