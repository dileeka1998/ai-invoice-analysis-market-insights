# APP-08 · Verified invoice analytics

Phase 3.1 implements CANVAS-01, the calculation layer for the interactive canvas. Phase 3.2 adds the manual dashboard and charts in CANVAS-02. The authenticated API computes reports from the same current review revisions as the [verified invoice register](VERIFIED_INVOICES.md). No model or external provider performs calculations.

## Demonstrate the dashboard

1. Sign in and open **Analytics**. Compare **Verified invoices** with **Included in spending**. Expand **Spending exclusions** to see unresolved fields. An invoice can have several issues, so the reason counts can exceed the number excluded.
2. Select a supplier in the chart or table to filter the dashboard. Choose a currency or an inclusive issue date range. Use **Clear filters** to return to all verified records. A date filter omits undated invoices even from the exclusion counts.
3. Hover over, tap or focus a bar to read its value. Each spending currency has its own total and charts. Bars use independent scales and show observed periods only. A dash indicates no eligible amount. A recorded zero is displayed as zero. **Tables** shows every observation and exact amount for the same selection.
4. Check **Invoice volume** for dated invoices that may lack a usable total. Under **Unit prices**, select a product, supplier, unit and currency together. A line in another currency can qualify even when its parent invoice falls outside the currency filter. Price exclusions count rows, plus invoices without line items when no currency filter applies.
5. After saving and verifying a review, use **Refresh** to fetch current data. The report order and selection stay in place.

The dashboard calls `GET /api/analytics/dashboard` once per filter change or refresh. It accepts only the shared supplier, currency and date filters and resolves all panels from the same verified records. Filter menus include options from the full signed-in register, including row currencies. The server returns exact totals, breakdowns, volume, price observations, contributing revision references and aggregate exclusion counts.

## Customize the report canvas

Phase 3.3 (APP-09) adds a local OpenUI canvas below the summary. To demonstrate it, open **Analytics** and choose **Customize**.

1. Hide **Unit prices** and move **Spending by supplier** to the first position. Each change appears immediately. At least one report must stay visible. Rechecking a hidden report adds it at the end.
2. Choose **Done** to close the controls. Select a supplier in the chart, then switch to **Tables**. Check that the same reports appear in the chosen order. Each spending report has a separate card for each currency. The counter tracks selected report types.
3. **Clear filters** restores the full selection of invoices. **Customize → Reset layout** restores the four original reports without changing the filters. The summary always describes the filtered data, including metrics whose panels are hidden.

Leaving Analytics or reloading the browser resets unsaved settings. Choose **Save workspace** to keep a copy you can reopen from **Saved workspaces**.

### How OpenUI works here

The [layout builder](../apps/web/src/features/analytics/canvas/layout.ts) accepts only distinct registered report names. For example, a two-report layout produces `root = AnalyticsCanvas([SupplierSpend(), InvoiceVolume()])`. The [renderer](../apps/web/src/features/analytics/canvas/OpenUICanvas.tsx) receives this local program. React supplies the existing report components and their data separately. No provider credentials or external model calls are required. Layout changes do not trigger analytics requests.

If the OpenUI module fails to load or the renderer rejects a layout, the standard React grid displays the same selected reports in the same order. An API error still clears the report view until a valid response arrives.

## Trace a value to its invoices

Phase 3.4 (APP-10, CANVAS-04) connects the canvas to the verified revisions used for each value.

1. Choose a currency total in **Gross spending**, a chart bar or a table value. A supplier name still filters the dashboard. Select its amount or bar to inspect the contributing invoices for that currency.
2. Check the supplier, invoice number or filename, date, verified revision and amount. The list loads up to five records at a time. A monthly volume count can include invoices with an unresolved amount. For unit prices, check the line item ID, description, unit and row currency.
3. Choose **View source**. The read-only viewer opens the recorded page for the reviewed gross total, issue date or row price. A manual mark takes precedence over an OCR box. A page link alone provides no exact highlight. If no location was recorded, the viewer opens page one and explains the limitation.
4. **Back to contributing invoices** returns to the same page of results. **Close** returns to the existing canvas. Escape backs out of a preview first and then closes the list.

For a live demonstration, the North Paper demo invoice contributed USD 50.00 to December 2026 spending. Selecting the bar opened invoice 1234 at revision 2. The viewer highlighted the invoice total on page 2. This example depends on the local records and can change after a review.

### Source integrity

Every spending group, currency total and volume point carries its own `sources` array of upload IDs and revisions. Each price point also carries its exact `rowId`. Equal amounts, repeated dates or identical product names do not determine which records appear. The OpenUI layout still contains report names only.

The list requests the signed-in user's verified detail for each visible reference and checks the ID, revision and price row when applicable. Opening the original checks the current review status and revision again before fetching the document. If a review was reopened, removed or replaced, use **Refresh analytics** to recompute the dashboard. The preview displays the original upload with reviewed locations. It does not edit reviews or retrieve historical versions. Changes made in another session while a preview is already open require a refresh.

## Save, reopen and export a workspace

Phase 3.5 (APP-11) lets each signed-in user keep private snapshots of verified analytics. A snapshot records the figures at the time of saving. Open it to reproduce a previous analysis, or switch to live data to check what has changed.

1. Open **Analytics**, choose a currency and issue dates, and select **Charts** or **Tables**. Under **Customize**, move **Invoice volume** first and hide a panel. If you have eligible unit prices, choose a price series.
2. Choose **Save workspace**, enter a name of up to 100 characters and select **Save snapshot**. The saved view opens with the name, local save time, mode and filters. Each save creates a separate copy, even if the name is reused.
3. Reload the page. Open **Analytics → Saved workspaces** and choose **Open**. Check the totals, panel order, visible panels and selected price series. The saved view is read-only. Select a value to inspect its contributors. The same source revision checks apply as on the live dashboard.
4. Choose **Export report** in the saved view or **Export** in the list. Each time, the dialog starts with **PDF** selected. Choose PDF, Excel (.xlsx), CSV or HTML and select **Download**. Cancel or press Escape to leave without downloading. The file uses the saved filters, totals, panel order and selected price series.

PDF and HTML are printable. Excel opens on **Report**, with section headings, wrapped notes and relative bars for chart panels. Bar lengths show absolute magnitudes within each unit. The numbers retain their signs. The **Data** sheet has a frozen filter row and separate columns for values, units and details. Excel keeps high-precision decimals as text when a numeric cell would lose precision. CSV uses UTF-8 and quotes fields. Text that might be interpreted as a spreadsheet formula is prefixed with an apostrophe. The browser generates PDF, Excel and CSV from the private snapshot. The existing HTML endpoint remains available.
5. Choose **Use live data** to fetch current verified results with the restored settings. Adjust the filters or layout and save again to keep another version. To remove a snapshot, leave that snapshot, open **Saved workspaces**, select its trash icon and confirm. Deleting a workspace leaves invoices and downloaded files intact.

### Storage and source changes

The API runs the MySQL migration for `analytics_workspaces` at startup. Each record belongs to one account. The in-memory test repository lasts only for the running process. The stored copy contains the filtered dashboard, including data for hidden panels, summary and exclusion counts, filter menu options and contributing revision references. It contains no original document files. Hiding a panel changes the report layout and leaves the summary intact.

Reopening, correcting or deleting an invoice leaves saved figures in place until the snapshot is deleted. A contributor whose verified revision is no longer available cannot be previewed from the snapshot. Switch to live data for current sources. Downloaded reports can contain sensitive supplier and pricing information. Keep them private and remove any copies separately.

### Workspace API

All routes require a session. The server takes the owner from the session. A missing or other user's snapshot returns HTTP 404. Writes also require the app origin.

| Request | Result |
| --- | --- |
| `GET /api/analytics/workspaces` | List the current account's names, IDs and save times, newest first. |
| `POST /api/analytics/workspaces` | Accept `name`, shared `filters`, ordered visible `layout`, `table` boolean, price `series` and the dashboard `version`. Return the saved workspace. |
| `GET /api/analytics/workspaces/:id` | Reopen the stored dashboard and settings. |
| `GET /api/analytics/workspaces/:id/report` | Download the printable HTML generated from the stored copy. |
| `DELETE /api/analytics/workspaces/:id` | Remove one saved copy and return HTTP 204. |

On save, the server recomputes the verified dashboard and compares its version with the one displayed. A mismatch returns HTTP 409. Refresh the dashboard, review the updated figures and save again. The server validates panel names and the price selection and supplies all report values itself.

If a filter removes the selected price series but leaves other choices, select a new series before saving a visible **Unit prices** panel. A hidden panel keeps its selection when available and otherwise uses the first available series.

## Try the reports

Sign in to the local application. Open a report in another tab on the same host and port. For the current demo, use [supplier spending](http://127.0.0.1:18086/api/analytics?metric=supplier-spend), [monthly spending](http://127.0.0.1:18086/api/analytics?metric=monthly-spend), [invoice volume](http://127.0.0.1:18086/api/analytics?metric=invoice-volume) or [product prices](http://127.0.0.1:18086/api/analytics?metric=product-prices). Substitute the configured web port for another installation.

The endpoint is `GET /api/analytics`. Supply exactly one `metric`. The server derives the owner from the session, rejects unknown arguments and sends `Cache-Control: no-store`. Reports cover the entire filtered selection, including records beyond the first invoice page.

| Metric | One point represents | Eligibility |
| --- | --- | --- |
| `supplier-spend` | Sum of reviewed gross invoice totals for a supplier and currency | Same requirements as the register. Supplier, unambiguous issue date, gross total and resolved currency |
| `monthly-spend` | Gross total for an issue month and currency | Same as supplier spending |
| `invoice-volume` | Number of verified uploads in an issue month | A resolved issue date. Unresolved prices or currencies do not prevent counting |
| `product-prices` | One reviewed gross unit price on the invoice date | Supplier, issue date, description, explicit unit, gross unit price and resolved currency. No unresolved-currency acknowledgement on the current revision |

Spending represents invoiced amounts. It does not establish that payment occurred. Credits subtract, a recorded zero remains zero, and missing months have no points. Decimal strings are summed as scaled integers with up to six fractional digits. Currencies are never converted or combined into one monetary total.

### Filters

- `from` and `to` are inclusive ISO issue dates such as `2026-12-01`. Verification dates do not determine the reporting period. An unresolved issue date cannot match a date filter.
- `supplier` matches the complete normalized name, ignoring case and repeated whitespace. Different spellings can still split one business. Separate verified uploads count separately, including duplicate copies.
- `currency` accepts a supported uppercase three-letter code. For prices, an explicit row currency takes precedence over the invoice currency. All other metrics filter on invoice currency.
- `product` and `unit` are optional only for `product-prices`. Match the complete description and unit after Unicode and whitespace normalization, preserving case. The engine does not equate a box with a piece or assume a standard pack size.

For example, `/api/analytics?metric=monthly-spend&from=2026-01-01&to=2026-12-31&currency=USD` returns the matching USD months. Invalid dates, reversed ranges, duplicate parameters, unsupported metrics and inappropriate filters return HTTP 400. A missing session returns 401.

### Inspect the evidence

- `filters` records the applied filters. `contributingInvoices` counts distinct contributing uploads.
- Each entry in `points` has `sources` containing the upload `id` and review `revision`. Price observations include `rowId`. Use `GET /api/invoices/verified/:id` to load the current reviewed invoice, compare the revision, then use **View source** in the register. If the revision differs or the record is gone, refresh the report. Reopening removes the record from new results until it is verified again.
- `excluded` explains why a matching record or price row could not contribute. A price report can have multiple exclusions per invoice. Records outside the filters do not appear. Empty points mean there are no qualifying observations.
- Plot prices as separate series by supplier, product, unit and currency. Preserve multiple observations on one date. No averaging, extrapolation or product identity matching is performed. One observation alone cannot establish a trend.

If the source supports the value, a reviewer can use **Add line-item column** to record a missing unit under **Unit**, **UOM** or **Unit of measure**. Link the values to the source and save and verify the review. Competing values leave the unit unresolved. Do not guess a unit to populate a chart.

## Reproduce the checks

With dependencies installed, run the checks from the repository root using Node 24 or newer. The web suite renders all 64 nonempty report arrangements with the installed OpenUI library. It also checks selection, movement, stale revisions, exact price row identity and source locations.

```powershell
npm.cmd --prefix apps/api test
npm.cmd --prefix apps/web test
npm.cmd --prefix apps/web run build
```

For the live checks, use a running local demo with fictional accounts. The tests read invoices without editing reviews and create, reopen, export and delete a temporary workspace. They also check that a second account cannot access it. Set the port to match your installation.

```powershell
$env:APP01_TEST_URL = 'http://127.0.0.1:18086'
try {
  node --test --test-name-pattern=analytics apps/api/test/access.test.cjs
} finally {
  Remove-Item Env:APP01_TEST_URL
}
```

The automated cases cover exact totals beyond JavaScript's safe integer range, boundary dates, mixed currencies, corrections, reopened reviews, filtered price observations and source reconciliation. The demo check on 16 December 2026 found two verified invoices. One contributed USD 50.00 to both spending views and one had an unresolved date and currency. There was one dated invoice and no eligible price observations across nine rows. These are application checks on a changing demo database, separate from DocILE extraction scores.

The API currently computes reports in memory per request. The dashboard and the individual price metric request extracted line items. Measure latency and memory with larger verified collections before adding frequent dashboard refreshes.
