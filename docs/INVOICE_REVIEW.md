# APP-04 Source-side invoice review

Open **Uploads**, select a completed upload, and choose **Review invoice**. The original PDF, PNG, or JPEG opens beside the editor on wider screens and above it on narrow screens. Page buttons show the stored OCR highlight. Zoom and page navigation are available in the preview. PDF previews are rendered locally by [Mozilla PDF.js](https://mozilla.github.io/pdf.js/examples/).

## Run and check

From the repository root with Docker Desktop running and the existing local `.env` in place:

```powershell
docker compose up --build --detach --wait
```

1. Sign in as Alice using the fictional credentials in the [application setup guide](APPLICATION_FOUNDATION.md). In **Uploads**, select an existing completed job or upload a test invoice.
2. Choose **Review invoice**. On a multi-page PDF, select a field's **Page** button and verify that the preview switches to the right page and highlights the extracted text.
3. Fix a header or a line-item value, fill a missing cell, or choose **Add line item**. Save the changes. Reopen the review and check the persisted values and **Recent changes**.
4. Open the same review in two tabs. Save from one tab and check that a save with an older revision in the second tab asks you to reload.
5. Sign in as Bob and confirm Alice's upload is absent. Both the private source endpoint and the review endpoints return 404 to another signed-in user.

New extractions show recognized invoice labels and table headings as read by OCR, including their casing and punctuation. The worker saves explicit label–value pairs outside extracted line items. For addresses, it also retains nearby continuation lines and preserves their line breaks. Known labels such as `CLIENT` retain a standard field ID for later analysis. Unfamiliar labels remain editable with their printed text and source coordinates. A prediction inferred without a clear label uses a readable version of its field ID, as do older records. The existing value highlight continues to point to the extracted value. Explicit currency marks attached to prices and totals are shown with those values. For single-page tables with clearly numbered items and quantity, unit-price, and total columns, the worker can reread the columns separately. It groups wrapped descriptions under the printed row number and uses the reread only if every quantity times price agrees with the printed row total. A bare symbol such as `$` does not identify an ISO currency code by itself.

The sidebar collapses when review opens. Use the **Workspace sidebar** button to expand it again. Page buttons identify fields with OCR coordinates. Review shows extracted and saved fields, plus columns explicitly added to the invoice. Use Add invoice field or Add line-item column to capture something the extractor missed. Saving a correction preserves the original prediction and its coordinates. Values entered from scratch have no OCR highlight. The editor preserves the currency and date text as entered.

## Invoice-specific fields and columns

Use **Add invoice field** to capture a printed label such as a reference, an exchange rate, or a separate tax total. An optional section groups related fields. Use **Add line-item column** to put the same printed label on each row, including new rows. Each row keeps its own value, so a printed `0%` is distinct from an empty cell. These labels can vary by invoice.

Use **Source page** to link an added value to a page. That link opens the page. OCR fields retain their existing bounding-box highlights. Save changes to record both the added labels and the values in the revision history. The original extraction remains available. The review accepts up to 40 additional fields and columns per invoice.

## Rows recovered from PDF text

On new multi-page PDF uploads, the worker checks the selectable text on pages where Tesseract found zero line items. If it finds at least two rows with descriptions and amounts, it adds those rows with their source positions and keeps the original header values and populated pages. Existing uploads keep their stored extraction. To test recovery on an existing file, upload it again after rebuilding the app.

Recovered rows show **PDF text, check source** in the review editor. Select a field's **Page** button to highlight its source in the PDF, then edit and save as usual. The review retains the original recovered value and highlight alongside the correction. Scanned PDFs with no usable text layer continue through the existing raster OCR path.

For a manual check, rebuild the Compose stack and upload a multi-page PDF with selectable table text that the raster OCR misses. In the public benchmark cache, `multipage-4p-za-5.pdf` is one example. Open **Review invoice**, confirm a recovered row on page 2, and save a correction. A single-page PDF and a scanned PNG provide controls for the ordinary extraction flow.

## Numbered tables on shaded image uploads

When a JPEG or PNG yields zero line items, the worker can retry table detection with a contrast-normalized copy. That copy helps find headings and printed row numbers on mixed light and dark backgrounds. The worker reads the cells from the original image and accepts the retry only when the existing numbered-table checks pass, including quantity times unit price matching the printed amount.

Review labels these rows **OCR retry, check source**. In the local browser regression, a newly uploaded copy of `actual-invoice-4.jpg` returned all 11 expected rows and 55 matching cells. The older completed record retains its stored result. Rebuild the Compose app and upload a new copy to see the new extraction.

## Extraction quality

Use the [APP-04 extraction comparison](INVOICE_EXTRACTION_COMPARISON.md) to repeat the worker baseline, compare it with a table-aware candidate, and check layouts held out from development.

## Storage

Each save appends a revision tied to the extracted invoice and signed-in editor. MySQL retains the revised values and the before-and-after changes. The UI displays the most recent 20 revisions. Each save uses a revision check to prevent overwriting newer changes. APP-03 records can be reviewed immediately after the migration. Formal verification is planned for APP-05.

## Edge-case evaluation

Use the [Invoice Extraction Benchmark v1](https://huggingface.co/datasets/drew-ipp/invoice-extraction-benchmark/raw/main/README.md) as a separate supplemental test. Its synthetic labels and three upload formats support paired checks for scan or photo degradation, multipage tables, currency and tax distinctions, missing invoice numbers, and inconsistent totals. Start with one clean example, clean and degraded versions from the same base document, and several cases with deliberately difficult field labels or totals. Keep track of the dataset revision, document IDs, and file hashes.

Compare the original extractor output with the answer keys, then independently check the review steps for each miss. Score only compatible extraction fields. For source highlights, manually verify page numbers and bounding boxes against the source image. Compare printed values with the document before saving a correction. For deliberately inconsistent totals, record the discrepancy as a review finding. Keep this suite separate from the frozen DocILE evaluation. The publisher identifies the benchmark as synthetic and vendor-produced and licenses the dataset under CC BY 4.0.

### Extended APP-04 smoke test

Seven files from [benchmark revision `446bab0`](https://huggingface.co/datasets/drew-ipp/invoice-extraction-benchmark/tree/446bab08662790cb39457792243bff5704373b95/corpus/v1) were verified against the manifest SHA-256s, uploaded to the local stack, and compared with the dataset's expected row counts. Values for additional PDF fields were checked against the source documents.

| Fixture | Extracted / expected rows | Review check |
| --- | ---: | --- |
| `tax-exclusive-vat-column-gb` | 5 / 5 | Saved per-row `VAT %` and `Amount Excl` and an invoice subtotal. |
| `tax-zero-rated-na` | 1 / 1 | Retained the printed `VAT 0% (zero-rated)` and `NAD 0.00`. |
| `currency-dual-usd-zar-1` | 3 / 3 | Preserved USD and ZAR columns, the exchange rate, and the payable currency. |
| `multipage-3p-na-3` | 39 / 35 | Saved item codes and linked separate carry-forward values to pages 1 and 3. |
| `photo-perspective-moderate` | 2 / 4 | Saved header corrections and manually entered a line item. |
| `scan-fax-moderate` | 4 / 4 | Filled the missing gross total. |
| `hard-wrong-vat-amount` | 4 / 4 | Retained the printed VAT label, VAT amount, and total as shown. |

Row counts measure completeness at a glance. Field and row correctness require checking the values and their alignment. On the dual-currency fixture, the extractor assigned USD to the amount due currency even though the payable box specifies ZAR. Automatic discovery of the additional fields and columns is a follow-up extraction task before APP-05.
