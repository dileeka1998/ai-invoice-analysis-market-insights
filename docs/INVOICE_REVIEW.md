# Invoice review and verification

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

The sidebar collapses when review opens. Use the **Workspace sidebar** button to expand it again. Page buttons identify fields with OCR coordinates. Review shows extracted and saved fields, plus columns explicitly added to the invoice. Use Add invoice field or Add line-item column to capture something the extractor missed. Saving a correction preserves the original prediction and its coordinates. Values entered from scratch can link to a page or carry a reviewer-marked highlight. The editor preserves the currency and date text as entered.

[Mark the source of an invoice value](ADDITIONAL_FEATURES.md#mark-the-source-of-an-invoice-value) to link a missing value or refine an existing highlight. Use **Mark source** beside a field or line-item cell, drag across the printed text, then save the review. Choose **Area** if the text isn’t selectable. A corrected OCR value uses an **OCR page** link until you mark the exact source.

## Invoice-specific fields and columns

Use **Add invoice field** to capture a printed label such as a reference, an exchange rate, or a separate tax total. An optional section groups related fields. Use **Add line-item column** to put the same printed label on each row, including new rows. Each row keeps its own value, so a printed `0%` is distinct from an empty cell. These labels can vary by invoice.

Use **Source page** to link an added value to a page. That link opens the page. OCR fields retain their existing bounding-box highlights. Save changes to record both the added labels and the values in the revision history. The original extraction remains available. The review accepts up to 40 additional fields and columns per invoice.

## APP-05 Verification

The review shows **Extracted** for the initial saved values, **Corrected** after a correction or reopening, and **Verified** after explicit confirmation. Check the values against the source, save any edits, then select **Verify invoice**. Link populated manual fields to a source page. In a new line item, **Source page for standard values** links the populated standard cells to one page. Additional columns can have their own source pages.

For recognized amount fields, use an explicit currency code such as `USD`. For a single-currency invoice, a source-linked **Currency** or **Invoice currency** document field can supply the code for amounts without an inline code. On a mixed-currency invoice, record the codes on the individual amounts. Optional blank values may remain unresolved. Future analysis commands will check their own required fields, dates, and currency rules.

Vendor name, invoice date, grand total, and currency appear in every review. Standard description, quantity, unit price, and total fields appear on each line item. Empty standard fields are highlighted in yellow. Fill the visible fields from the printed invoice and link manually entered values to their source page.

**Terms and conditions** is an optional multiline field. New extractions can prefill it from a clearly labeled section and highlight the source text. You can also enter the terms manually and link the source page. Leaving it blank does not trigger an analysis warning.

Saving edits or verifying with incomplete analysis fields opens a confirmation listing the missing values. Choose **OK** to continue or **Cancel** to return to the review. If the source leaves currency unstated, verification records that currency is unresolved. Currency-dependent analysis must exclude those amounts. Reopen and verify again if the currency is later confirmed.

To delete an invoice, choose **Delete upload** on its row in **Uploads** and confirm. This permanently removes the uploaded document, extracted values, and review revisions. An upload that is actively processing becomes deletable after extraction finishes or times out.

Verified values are read-only. **Reopen invoice** records a new revision and restores editing. Save any changes and verify again to confirm the updated revision. **Recent changes** shows both verification and reopen events along with earlier corrections.

### Manual verification check

1. Open a completed invoice with source-backed values. Edit one recognized amount to include its printed currency code if needed. Save and confirm the status changes to **Corrected**.
2. Select **Verify invoice**, reload, and confirm that **Verified**, its timestamp, and source-page buttons are available. Open **Recent changes** and check the verification event.
3. Open the same invoice in two tabs. Reopen it in one tab and try reopening from the stale tab. Reload the stale tab when prompted and confirm it shows **Corrected**.
4. Save a correction and verify again. Confirm the earlier verification and reopen events remain in history and the original OCR value is still available on an edited field.

## Rows recovered from PDF text

On new multi-page PDF uploads, the worker checks the selectable text on pages where Tesseract found zero line items. If it finds at least two rows with descriptions and amounts, it adds those rows with their source positions and keeps the original header values and populated pages. Existing uploads keep their stored extraction. To test recovery on an existing file, upload it again after rebuilding the app.

Recovered rows show **PDF text, check source** in the review editor. Select a field's **Page** button to highlight its source in the PDF, then edit and save as usual. The review retains the original recovered value and highlight alongside the correction. Scanned PDFs with no usable text layer continue through the existing raster OCR path.

For a manual check, rebuild the Compose stack and upload a multi-page PDF with selectable table text that the raster OCR misses. In the public benchmark cache, `multipage-4p-za-5.pdf` is one example. Open **Review invoice**, confirm a recovered row on page 2, and save a correction. A single-page PDF and a scanned PNG provide controls for the ordinary extraction flow.

## Numbered tables on shaded image uploads

When a JPEG or PNG yields zero line items, the worker can retry table detection with a contrast-normalized copy. That copy helps find headings and printed row numbers on mixed light and dark backgrounds. The worker reads the cells from the original image and accepts the retry only when the existing numbered-table checks pass, including quantity times unit price matching the printed amount.

Review labels these rows **OCR retry, check source**. In the local browser regression, a newly uploaded copy of `actual-invoice-4.jpg` returned all 11 expected rows and 55 matching cells. The older completed record retains its stored result. Rebuild the Compose app and upload a new copy to see the new extraction.

The retry can also correct a partially read image table when all quantities are missing. It requires a visible reference heading and one printed row reference aligned with each extracted total. It rereads quantities and descriptions in their own columns, retains the original prices and totals, and accepts the rows only when every quantity times price matches its total. On an additional gridded JPEG, this recovered **2, 4, 3, and 1** and separated descriptions that originally ran into adjacent rows. OCR spelling errors can still require review.

On a recovered table, the app can also reread a printed **Total** just below the rows. The contrast pass accepts one printed value that agrees with the sum of the recovered row totals and retains the printed value’s source box. If the check fails, enter the printed value in **Grand total**.

## Extraction quality

Use the [APP-04 extraction comparison](INVOICE_EXTRACTION_COMPARISON.md) to repeat the worker baseline, compare it with a table-aware candidate, and check layouts held out from development.

For otherwise empty extractions, the rules worker can also recognize a bilingual table with `QTÉ/QTY`, `PRIX/PRICE`, and `EXTENSION` headings. It preserves the printed captions, wrapped description, and value highlights. On a local bilingual JPEG, the worker recovered one row with quantity **6**, unit price **$47.23**, and line extension **$283.38**. In that layout it also separated header columns and recovered the distinct **$320.22** invoice total. The printed dollar symbol alone leaves the currency code unresolved.

### Choose the extraction pipeline

The default in `.env` is `EXTRACTION_PIPELINE=ocr-rules`. To try LayoutLMv3, set these values in `.env` from the repository root. Use your fine-tuned checkpoint path, relative to `LAYOUTLMV3_CHECKPOINT_DIR`.

```dotenv
EXTRACTION_PIPELINE=layoutlmv3
LAYOUTLMV3_MODEL_CACHE=./.local-models
LAYOUTLMV3_CHECKPOINT_DIR=./.local-runs/model02
LAYOUTLMV3_CHECKPOINT=model02-<run-id>/invoice-model.safetensors
```

The model cache must contain the pinned `cfbbbff0762e6aab37086fdd4739ad14fe7d5db4` LayoutLMv3 config and tokenizer directory from the research setup. If you still have the private checkpoint study, its `candidate-600.json` records the selected checkpoint path. [Model setup](MODEL_FINE_TUNING.md)

```powershell
docker compose up --build --detach extraction
docker compose logs --tail 30 extraction
```

The first LayoutLMv3 image build installs the CPU model dependencies. Inference reads the local assets from read-only mounts. For new uploads, **Extracted invoice** identifies the pipeline that produced the result. The model pipeline also uses Tesseract to supply words and boxes. The rules pipeline includes its table recovery paths. To return to the usual extractor, set `EXTRACTION_PIPELINE=ocr-rules` and rerun the same Compose command. Upload a new copy of an invoice to compare pipelines. Existing stored extractions and their review history stay attached to the original upload.

## Storage

Each correction, verification, or reopening appends a revision tied to the extracted invoice and signed-in actor. MySQL retains the revised values and the audit events. The UI displays the most recent 20 revisions. Every write checks the current revision inside the owner-scoped transaction. Existing reviews with a saved correction load as **Corrected**. Existing extracted invoices with no review history load as **Extracted**.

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

Row counts measure completeness at a glance. Field and row correctness require checking the values and their alignment. On the dual-currency fixture, the extractor assigned USD to the amount due currency even though the payable box specifies ZAR. The reviewer can correct the currency using the printed source before verification.
