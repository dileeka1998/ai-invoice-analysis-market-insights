# APP-07 · Verified invoices and supplier totals

## Walkthrough

1. In **Uploads**, choose an invoice and select **Review**. Check the values against the document. Save any changes and verify the invoice. Verification records the review decision. An incomplete document can still be verified with the existing acknowledgements.
2. In **Invoices**, select the invoice number or filename to see the reviewed line items. **View source** opens the same review editor with the original PDF or image. **Back to invoices** returns to the filtered list and fetches the current review state.
3. Search by supplier, invoice number or filename. Filter by supplier, currency, inclusive issue dates or inclusion in supplier totals. An unresolved date cannot match a date range. The counts reflect all matching records across pages.
4. Choose **Supplier totals**. Each row covers one normalized supplier name and one currency. Choose **View invoices** to see the contributing records. **Back to supplier totals** restores the summary filters. The summary uses all eligible rows matching the search, supplier, currency and dates. It clears the list's inclusion filter.
5. For an **Excluded** record, inspect the named fields against the source. If a correction is needed, reopen the invoice. Reopening removes it from the register and totals until verification. Use **Refresh** after changes made in another session.

An empty workspace has no verified uploads. The example invoices in the APP-01 access tests remain available through their original endpoints and never contribute to this register.

## How a total is calculated

The register reads the latest review revision for each completed upload owned by the signed-in account. It looks up the newest revision before checking its verification status. It applies saved values, including deliberate clears, through the same mapper as the review editor. It never changes the original extraction or substitutes a comparison run. Deleting the upload removes its contribution. Separate verified uploads count separately, even if the same document was uploaded twice.

| Input | Treatment |
| --- | --- |
| Supplier | Normalize Unicode, spaces and case for matching. Display the most recently verified spelling in the directory. No fuzzy matching or company identity inference. |
| Invoice number | Preserve text and leading zeros. Fall back to the filename for navigation. |
| Issue date | Require a real calendar date. Accept year-first, unambiguous numeric or supported English month-name forms. For example, 12/15/2026 resolves to 2026-12-15. The date 2/10/2020 stays unresolved. |
| Grand total | Use the reviewed gross invoice total. Amount due, net total and the sum of extracted lines are separate concepts. Accept signed decimal amounts with up to six fractional digits, a decimal point and optional comma thousands grouping. |
| Currency | Require a supported explicit code from the invoice currency or total. A symbol alone cannot establish a code. Conflicting codes and the unresolved-currency verification flag prevent inclusion. Each currency has its own subtotal. |
| Line items | Preserve row identity, descriptions, quantity, units and gross prices. An explicit row currency takes precedence over the document default. Extra, unparsed or competing fields appear with their labels. Missing values stay empty. |

A verified record needs all four of supplier, issue date, gross total and currency for supplier totals. The API adds scaled integers at six decimal places and returns decimal strings. No exchange rates are applied. Supplier names are grouping keys, so different spellings can split one company and identical names can combine different companies. The source links allow these cases to be checked.

## API and checks

The [analytics engine](ANALYTICS_ENGINE.md) shares the register's spending rules and provides invoice revision references for each result. Product price observations also support reviewed unit columns labelled **Unit**, **UOM** or **Unit of measure**.

- `GET /api/invoices/verified` accepts `search`, `supplier`, `currency`, `from`, `to`, `eligibility` (included or excluded), `page` and `pageSize` (5, 10, 25 or 50). It returns the invoice page, counts, filter options and grouped totals.
- `GET /api/invoices/verified/:id` returns the current verified record and its reviewed rows for an upload UUID. Foreign, missing and reopened uploads return 404 for a valid ID. Both endpoints require a session and disable caching.
- The API reads current reviews on demand. It loads the owner's verified headers and snapshots, filters and aggregates them in application memory, then slices the invoice page. Only a detail request loads extracted line items. This trades per-request work for a single source of truth. Measure this cost before expanding to large collections.

Run the checks from the repository root with existing dependencies.

```powershell
npm.cmd --prefix apps/api test
npm.cmd --prefix apps/web run build
```

The automated cases cover access, normalization, original values, added rows, exclusions, currency separation, exact arithmetic, drill-down and reopening. For a manual check, verify two fictional invoices for the same supplier with USD 0.10 and USD 0.20. Expect USD 0.30 and two contributing records. An additional EUR invoice must produce a separate total. Confirm that reopening one of the USD invoices removes its amount on refresh.
