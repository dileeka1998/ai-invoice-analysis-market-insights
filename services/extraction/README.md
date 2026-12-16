# APP-03 Invoice extraction worker

For the original ensemble, Enhanced table recovery and comparisons, see the [APP-06 setup and demo](../../docs/APP_ENSEMBLE.md).
The worker loads the configured models at startup. The API records the requested method on each job.

The Docker Compose stack runs a Python worker alongside the NestJS API, React frontend, and MySQL. The worker runs English Tesseract OCR locally and passes its words and page geometry to the existing rules for invoice headers and line items. The rules use the same shared word format as the evaluated DocILE baseline. The worker can also run the experimental LayoutLMv3 pipeline. See the [invoice processing demo](../../docs/demo/README.md) for how both pipelines read uploads and prepare results for review.

## Run and test

Start Docker Desktop. From the repository root, use the existing local `.env` from the [application setup guide](../../docs/APPLICATION_FOUNDATION.md).

```powershell
docker compose up --build --detach --wait
```

1. Open [the local workspace](http://127.0.0.1:8080) and sign in as Alice using the fictional credentials in the application setup guide.
2. In **Uploads**, submit a clear English invoice as a PDF, PNG, or JPEG. A useful test invoice has an invoice number, a description/quantity/price/amount header row, and at least one line item. Use a multi-page PDF to exercise page provenance.
3. Keep **Uploads** open. The job list checks for updates every three seconds while queued or processing jobs are visible. A short extraction may complete between checks. Select the completed upload and check the read-only **Extracted invoice** panel for values, line items, and page numbers.
4. Reload and reselect the job. The same result should appear. Sign in as Bob and verify that the upload is absent. The result route also returns 404 if Bob requests Alice's job ID.
5. To check a processing failure, upload a small PDF with a valid signature and corrupted document contents. It can pass the upload check and should fail during decoding with a reason visible on the job.

```powershell
docker compose logs --tail 50 extraction
docker compose stop
```

To verify stored coordinates as Alice, select the completed upload and run the following in the browser's DevTools Console after replacing `<job-id>` with the job ID from **Network → upload-jobs**.

```js
await fetch('/api/upload-jobs/<job-id>/extraction').then(response => response.json())
```

Result fields expose a zero-based `pageIndex` and a normalized `bbox` in left, top, right, bottom order. The UI displays page numbers starting at one. PDF coordinates follow rendered page rotation. Image coordinates follow EXIF orientation. If the rules find no fields or rows, the job can still complete and the result shows which groups are empty.

## Persistence and processing limits

- The worker claims the oldest available queued job using a MySQL row lock. It has a three-minute processing deadline. If the worker exits while processing, the job becomes **Timed out** when that deadline passes.
- The worker stores the validated extraction contract in `extraction_predictions` and the initial read-only invoice snapshot in `extracted_invoices`. Both writes and the completed status commit together. The API returns the snapshot to the job owner.
- The upload limit is 10 MiB. Processing accepts unlocked PDFs up to 25 pages and single PNG or JPEG images of up to 25 megapixels. The worker downsizes large OCR inputs to a maximum edge of 3000 pixels. OCR uses the English Tesseract language data. [Tesseract word coordinates](https://tesseract-ocr.github.io/tessdoc/Command-Line-Usage.html#tsv-output)
- This stage shows extracted values in **Uploads**. [APP-04](../../docs/INVOICE_REVIEW.md) adds the source-page preview and corrections.
