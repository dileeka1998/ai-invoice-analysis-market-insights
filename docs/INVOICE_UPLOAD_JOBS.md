# APP-02 Invoice uploads and processing jobs

[Stage index](progress/README.md) · [APP-01 application setup](APPLICATION_FOUNDATION.md)

The sign-in page and browser title use the **ai-invoice-analysis-market-insights** project name. Signed-in users can switch between **Invoices** and **Uploads**.

## Upload and job behavior

- Upload one PDF, scanned PNG, or phone-photo JPEG at a time, up to 10 MiB. The API checks the file signature and matching extension and treats the multipart MIME type as advisory. This is an intake check. The [APP-03 extraction worker](../services/extraction/README.md) decodes the stored document. The private file data stays in MySQL with its job and owner. The public API returns the job status and metadata. [NestJS file uploads](https://docs.nestjs.com/techniques/file-upload) · [OWASP upload guidance](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html)
- The API scopes job queries to the signed-in user. A foreign job ID produces the same 404 response as a missing job. Uploads and brief requests use the existing session and origin guards.
- Upload requests carry a UUID in `Idempotency-Key`. The database enforces uniqueness per user, and a retry with the same filename and bytes returns the existing job. Reusing that key with different content or a different filename returns HTTP 409. The form retains the key when retrying the selected file.
- APP-02 inserts jobs as **Queued**. Queued and processing jobs show a progress bar whose fill represents milestones. Finished jobs show their status and any failure message. A processing deadline applies once the worker claims a job.

## Finding an upload

**Uploads** contains the upload form and the job list. Choose a file or drop it onto the upload area. Search by part of a filename and combine **Processing status**, **Review status** and **Extraction method**. **Clear filters** returns to the newest jobs. The list starts with five rows per page. Choose 10, 25 or 50 under **Per page** for longer lists. New uploads reset the filters and open the first page.

Only completed uploads have a review status. **Awaiting review** means no revision has been saved. **Corrections saved** includes reopened invoices. **Verified** means the latest revision was verified. The list refreshes when you return from **Review**. If the updated status no longer matches the filters, the invoice leaves the filtered list.

Choose a completed filename to open **Invoice details**. The **Invoice** view keeps quantities, unit prices and amounts in fixed columns. A dash marks a missing value. Turn on **Show sources and scores** to see page references and available model scores. For jobs with multiple methods, **Compare methods** shows the original predictions side by side. **Processing** separates shared OCR from the selected extraction step. **Review invoice** opens the editor. **Back to uploads** restores the filters, page, scroll position and any file selected for the next upload while you stay in the workspace.

The authenticated `GET /api/upload-jobs/page` accepts `search`, `status`, `reviewStatus` (`extracted`, `corrected` or `verified`), `pipeline`, `page` (starting at 1) and `pageSize`. The server filters the owner's complete history before paging, ordered by creation time and job ID, newest first. It returns `items`, `total` and `hasActive`. Each row includes the latest `reviewStatus` or `null` for jobs without a completed extraction. The activity check covers jobs matching the name and method across all statuses, so an active job can appear in a completed-only list when it finishes. The original `GET /api/upload-jobs` still returns an array of the most recent 50 jobs.

## OpenUI upload brief

Choose **Brief** on a job to open its own page. For completed jobs, **View invoice details** switches to extracted fields and **Review invoice** opens the editor. The React feature renders OpenUI Lang using a small library of registered components for status, file details, and next steps. Job status and file details come from the owner’s upload record. Generated layouts can arrange those components within the allowed templates. The renderer loads when a brief is requested. [OpenUI React renderer](https://www.openui.com/docs/surfaces/react) · [OpenUI component definitions](https://www.openui.com/docs/openui-lang/defining-components)

For a completed upload, the brief and invoice panel load the latest saved review. The brief shows the current review status, vendor, invoice date, grand total, currency, and line-item count when available. The brief previews up to five line items. Expand the preview to see the remaining rows. The **Invoice** view shows the saved fields and line items after a correction. Save your edits in **Review invoice**, return to **Uploads**, and generate the brief to see them.

The default preview uses a local OpenUI Lang layout. To enable model-generated layouts, set the following values in the local `.env` and recreate the API container. The base URL should include the provider's API prefix, for example `https://provider.example/v1`. The API appends `/chat/completions`. Supply a key only if your provider requires it.

```dotenv
OPENUI_API_BASE_URL=
OPENUI_MODEL=
OPENUI_API_KEY=
```

The provider receives the job status and the fixed layout instructions. File bytes, names, account details, and invoice contents stay in the application. If the provider fails or returns a layout outside the allowed set, the local layout appears.

## Run and check manually

With Docker Desktop running and the APP-01 `.env` already set up, run from the repository root:

```powershell
docker compose up --build --detach --wait
```

Open [the local workspace](http://127.0.0.1:8080) and sign in using the two fictional users in the [APP-01 guide](APPLICATION_FOUNDATION.md).

1. Check that the sign-in screen shows the new project name.
2. As Alice, choose **Uploads** and upload a PDF, PNG, or JPEG. Confirm the job appears in the list and survives a page refresh. With the APP-03 worker running, it may leave **Queued** quickly.
3. Select the job and generate its brief. Confirm the status, file details, and next step agree with the job list.
4. Try an unsupported file with a `.pdf` extension. Confirm that the API rejects its contents and that the list does not gain a job.
5. Sign in as Bob. Alice's upload should be absent. An authenticated request to Alice's job URL should return 404.

Run the API tests and build the frontend:

```powershell
npm --prefix apps/api test
npm --prefix apps/web run build
```

The API tests live with the APP-01 access tests and cover idempotent retries, supported and rejected uploads, ownership, timeout display, and the optional OpenUI provider path using a local test double. The feature code lives in `apps/api/src/jobs/` and `apps/web/src/features/jobs/`.

The implementation check used native MySQL 8.0 and Chrome against the built React app. It verified persisted upload bytes, cross-user isolation, the local OpenUI rendering, and the new landing page.
