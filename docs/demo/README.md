# Demo: From invoice upload to review

## Follow one invoice

Imagine uploading a one-page invoice from **Northline Office Supplies**. It has an invoice number, one line item, and a total.

```text
Northline Office Supplies
Invoice #: DEMO-104
Currency: USD

DESCRIPTION       QTY    PRICE    TOTAL
Notebook            2     4.50     9.00

Grand total: USD 9.00
Terms and conditions
Payment due within 30 days.
```

Use this fictional invoice to follow what each part of the system does.

1. **Upload.** The NestJS API stores the file and queues a job in MySQL. The Python worker claims it. The app accepts PDF, PNG, and JPEG.
2. **Read the page.** Tesseract reads words such as `Invoice #:` and `DEMO-104`. It also captures each word’s location on the page. Both pipelines receive these words and positions in a format called `SharedOCR`.
3. **Extract fields and rows.** The chosen pipeline identifies `DEMO-104` as the invoice number and groups `Notebook`, `2`, `4.50`, and `9.00` into a line item.
4. **Prepare for review.** Shared helpers can display the printed label **Invoice #:**, preserve a currency marker beside a price, and capture extra text such as the payment terms. The rules pipeline can also use the recovery helpers below.
5. **Review.** In **Uploads**, open the completed job and choose **Review invoice**. The **Page** link highlights the source of a detected value. Correct any mistakes, then save or verify. If a field needed for analysis is missing, the app shows a warning and lets you choose whether to continue.

## How the two pipelines differ

| Pipeline | What it does with the OCR result |
| --- | --- |
| **OCR + rules** (`ocr-rules`, the default) | Looks for known headings and nearby values. It uses column positions to group values into line items and can try the recovery steps below. |
| **OCR + LayoutLMv3** (`layoutlmv3`, experimental) | Uses a trained model to label words based on their text, their positions, and the page image. It groups the predictions into invoice fields and line items. |

The worker selects one pipeline at startup using `EXTRACTION_PIPELINE` in `.env`. Switching pipelines affects newly processed jobs. Follow [Choose the extraction pipeline](../INVOICE_REVIEW.md#choose-the-extraction-pipeline) for the model setup and restart commands.

## What happens when the first read misses something?

| Example | Recovery in the OCR + rules pipeline |
| --- | --- |
| A bilingual table uses **QTÉ/QTY** | If the first pass found no rows, a helper checks for bilingual column headings and tries to recover the rows. |
| Quantities are missing or descriptions run across rows | For supported numbered layouts, the worker rereads cells by column. It checks quantities, prices, and row totals against one another before accepting the result. |
| A shaded table is hard to read | The worker can retry Tesseract with higher contrast to locate the table, then reread the cells on the original image. |
| A grand total is printed below a recovered image table | The worker can capture the printed total when it agrees with the sum of the recovered row totals. |
| A page in a multipage PDF has no extracted rows | The worker can try that page’s embedded text for a table. |

These cases still benefit from source review. An invoice that prints only `$` gives the reviewer a currency symbol, and the currency code can stay unresolved if the invoice never states it.

## Try it in the app

1. [Start the local app](../APPLICATION_FOUNDATION.md) and sign in with a demo account.
2. Keep `EXTRACTION_PIPELINE=ocr-rules` for the first run. Upload a test invoice as a PDF, PNG, or JPEG. You can copy the fictional text above into a document and export it as a PDF.
3. Open the completed job. Check the invoice number and compare the quantity, unit price, and line total with the source shown in **Review invoice**.
4. Edit a value and save. Reopen the review to check the saved correction. Verify the invoice when you’ve finished checking it.
5. If you have the local LayoutLMv3 checkpoint, [switch pipelines](../INVOICE_REVIEW.md#choose-the-extraction-pipeline), restart the worker, and upload a fresh copy of the same invoice. Compare the results and check the pipeline name in **Extracted invoice**.

## Find the code

| Part | Code |
| --- | --- |
| Job flow and result storage | [Worker](../../services/extraction/worker.py), [MySQL repository](../../services/extraction/repository.py) |
| Reading pages and words | [App OCR](../../services/extraction/ocr.py), [SharedOCR](../../research/data/shared_ocr.py) |
| Extracting headers and line items | [Header rules](../../research/baseline/header_rules.py), [Line-item rules](../../research/baseline/line_item_rules.py), [LayoutLMv3](../../services/extraction/layoutlmv3.py) |
| Preparing review values and recovering tables | [Review record builder](../../services/extraction/predictions.py), [Bilingual tables](../../services/extraction/bilingual_tables.py), [Numbered tables](../../services/extraction/numbered_tables.py), [Image recovery](../../services/extraction/image_table_recovery.py), [PDF text recovery](../../services/extraction/pdf_text_tables.py) |

MySQL stores both the raw extractor output and the result prepared for review. Recovery helpers can add fields and rows to the review result. DocILE experiments can use cached docTR words, and Paddle is used in separate benchmark experiments. When comparing scores, check which OCR engine and recovery helpers each result includes. [Research results](../results/README.md)
