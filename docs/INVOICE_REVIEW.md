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

The sidebar collapses when review opens. Use the **Workspace sidebar** button to expand it again. Page buttons identify fields with OCR coordinates. Missing fields start empty. Saving a correction preserves the original prediction and its coordinates. Values entered from scratch have no OCR highlight. The editor preserves the currency and date text as entered.

## Storage

Each save appends a revision tied to the extracted invoice and signed-in editor. MySQL retains the revised values and the before-and-after changes. The UI displays the most recent 20 revisions. Each save uses a revision check to prevent overwriting newer changes. APP-03 records can be reviewed immediately after the migration. Formal verification is planned for APP-05.

## Edge-case evaluation

Use the [Invoice Extraction Benchmark v1](https://huggingface.co/datasets/drew-ipp/invoice-extraction-benchmark/raw/main/README.md) as a separate supplemental test. Its synthetic labels and three upload formats support paired checks for scan or photo degradation, multipage tables, currency and tax distinctions, missing invoice numbers, and inconsistent totals. Start with one clean example, clean and degraded versions from the same base document, and several cases with deliberately difficult field labels or totals. Keep track of the dataset revision, document IDs, and file hashes.

Compare the original extractor output with the answer keys, then independently check the review steps for each miss. Score only compatible extraction fields. For source highlights, manually verify page numbers and bounding boxes against the source image. Compare printed values with the document before saving a correction. For deliberately inconsistent totals, record the discrepancy as a review finding. Keep this suite separate from the frozen DocILE evaluation. The publisher identifies the benchmark as synthetic and vendor-produced and licenses the dataset under CC BY 4.0.
