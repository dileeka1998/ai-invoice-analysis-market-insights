# APP-14 · Market insights

Open **Analytics → Market insights** in the live workspace. If you have opened a saved analysis, choose **Use live data** first. The market view has its own invoice and release selectors. **Back to analytics** restores the dashboard filters, report order and chart or table preference.

## Walkthrough

1. Select a verified invoice and line item. The register shows ten invoices per page. The first row opens automatically. Its source ID can differ from its position in the list. **Inspect invoice** checks the revision and opens the source viewer. If the price has no linked location, check the document manually.
2. Read **Purchase comparison**. Missing fields appear by name. Check them against the source in Uploads and verify any corrections. For example, a quantity of 500 alone cannot tell us whether the unit is kg or g. Leave a unit blank if the document gives no evidence for it.
3. Select a **World Bank release** to explore monthly aluminium prices, including when there are no eligible purchases. **Source and coverage** identifies the publisher, release, original file, retrieval date, snapshot ID and gaps. Select a bar to read the amount. **Chart through** moves the six-month window. The chart initially ends at the invoice month when it lies inside the release range, otherwise at the release end. The comparison always uses the invoice month. Missing observations stay blank.
4. For an eligible primary unalloyed aluminium ingot, check the grade and terms. Enter the documented purity from 99.7% through 100%, confirm the product, market and price basis, and record the evidence. Do not confirm when freight, tax, delivery or market differences prevent a like-for-like comparison. **Confirm match** stores a decision for this verified revision and row. **Revoke confirmation** removes it. A new verified revision needs a fresh decision.
5. For LKR purchases, select the corresponding **CBSL release**. USD prices require only the commodity release. Missing months block a match even when the chart shows other months. See [source imports](MARKET_DATA.md) if a release is absent.
6. Read the purchase and monthly reference in the same currency and unit. The signed difference is the purchase price minus the reference. The percentage uses the reference as denominator. A positive difference alone cannot establish overcharging or achievable savings.
7. When the external comparison is unavailable, **Earlier purchases** shows qualifying earlier verified rows across suppliers with the same normalised description, currency and unit. Inspect their sources and check equivalence before interpreting differences. Incomplete purchases and credits cannot supply this comparison.

**Refresh** reloads the register and releases and resets the selection and unsaved evidence. Changing the purchase clears the evidence draft. Changing releases for the same row preserves it. A stale or reopened review requires fresh verification or a reload.

## Save and export a market report

Phase 4.4 adds **Saved market reports** in Market insights. Dashboard workspaces remain separate.

1. Choose the verified purchase. Optionally select the source releases, chart window and highlighted month. When the comparison and any selected chart finish loading, choose **Save report**, give it a name and choose **Save snapshot**.
2. A read-only copy opens. A matched row preserves the reference price, difference, currency, unit conversion and recorded evidence. Other rows preserve the reason, missing fields and any earlier purchases returned for that row. The report excludes unsubmitted form entries. Saving never confirms a match.
3. **Saved market reports** lists your copies, newest first. Open one to inspect the stored values. Selecting another bar changes the on-screen readout only. **Inspect invoice** checks the current revision. A reopened, changed or deleted invoice may prevent source preview while the saved values remain available.
4. Choose **Export report** or **Export** in the saved list. **PDF** is selected each time. You can also choose Excel (.xlsx), CSV or HTML. Select **Download** to create the file or **Cancel** to leave without exporting. All formats use the original saved chart month and include supplier details, source references and recorded confirmation notes. Keep downloads private and review the source reuse notes before sharing.
5. In Excel, open **Report** to read the section summaries and see the highlighted chart month. Use **Data** to filter the individual fields and observations. Numeric prices retain their units in a separate column.
6. Choose **Use live data** to return to the current register. Delete a copy from the saved list after leaving it. Deleting an invoice or revoking a confirmation leaves existing reports intact. Deleting a report leaves invoices, decisions and downloaded copies intact.

### Storage and API

The API runs migration `MarketReports1765584000008` on startup with MySQL. The new `market_reports` table stores each owner's named snapshots in JSON. In-memory demo storage lasts only for the API process lifetime. Each save creates a new record.

| Request | Purpose |
| --- | --- |
| `GET /api/market/reports` | List names, IDs and save times for the current account. |
| `POST /api/market/reports` | Recheck and save one comparison. |
| `GET /api/market/reports/:id` | Read a saved snapshot without querying current prices. |
| `GET /api/market/reports/:id/report` | Download the printable HTML snapshot. |
| `DELETE /api/market/reports/:id` | Remove this private copy. |

Use the current session and the application origin for writes. Send `name` (1–100 characters), invoice `id`, numeric `revision` and `rowId`, and the `version` from the live comparison. Include the same explicit `commodity` and `fx` snapshot IDs when selected. With a commodity, also send `end` and `selected` as YYYY-MM within the displayed window. The server derives up to six observations from that release, preserving gaps. It calculates comparisons using the invoice month regardless of the chart selection.

Before saving, the API recomputes the comparison for this account. A different revision, decision or eligible purchase history can cause HTTP 409. Refresh and inspect the live result before saving again. Missing or inaccessible records return 404. The server rejects client-supplied prices and evidence in report requests.

## Implementation and checks

The local OpenUI program contains three registered panel names. React holds invoice data and reviewer evidence. The standard renderer provides a fallback. The [comparison API](MARKET_COMPARISONS.md) checks ownership, revision, eligibility and source months and calculates prices. The browser scales bars and formats decimal strings. The live timeline requests at most six monthly observations per window. Only the explicit confirmation and revocation actions write reviewer decisions.

Run from the repository root.

```powershell
npm.cmd --prefix apps/web test
npm.cmd --prefix apps/web run build
npm.cmd --prefix apps/api test
```

For a reproducible calculation without editing demo invoices, follow the [isolated MySQL example](MARKET_COMPARISONS.md#demonstrate-the-feasibility-example). Its fictional January 2026 purchase at LKR 1,100/kg yields LKR 972.9331822/kg and a difference of +13.06% with the stated releases. The temporary invoice disappears when the test finishes. It will not appear in the live register.

For a browser check, inspect a row missing its unit, select a release, change the chart month, open the invoice source and return to Analytics. Check that the original dashboard settings remain. In a test account with an eligible row, check the required evidence fields, switch releases, confirm and revoke, then check a different row. A selection from the previous row must never authorize the new one.
