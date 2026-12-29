# APP-13 · Compare verified purchases

Phase 4.2 adds a signed-in API for comparing a verified line item with the monthly World Bank aluminium series. The comparison can use a CBSL monthly average when the invoice price is in LKR. [Import the source releases](MARKET_DATA.md) before running a matched example. The existing dashboard and exports are unchanged.

## Decision rules

1. The API loads the signed-in account’s latest verified revision and locates one row by its ID. It uses reviewed values, including corrections. The client cannot supply the purchase price or benchmark amount.
2. A purchase needs a supplier, unambiguous issue date, description, explicit unit, resolved currency and positive gross unit price. Explicit row currency takes precedence. An unresolved currency acknowledgement blocks the comparison. A parsed quantity or amount of zero or less also blocks it. The calculation does not infer a price from the total.
3. The pilot accepts descriptions containing aluminium or aluminum and ingot or ingots. It rejects indicators such as alloy, scrap, secondary material and finished frames. A percentage in the description must agree with the confirmation. These checks screen candidates. A human must verify the material, grade, market and delivery and tax basis from evidence. Do not confirm an unclear description or assume a local delivered price is comparable to an international settlement price.
4. Only unalloyed primary ingots at least 99.7% pure qualify. Use the settlement-price series from January 2005 onward. The earlier cash-price basis is excluded. The reviewer must record an evidence note for the current invoice revision and row. A matching description elsewhere never inherits the decision.
5. Use exactly the issue month in each selected snapshot. Require a USD price per metric tonne and, for LKR, a period average in LKR per USD. A missing month stays missing. The API never selects the latest rate, interpolates a gap or changes release automatically.

### Calculation

| Invoice price unit | Accepted examples | Units per metric tonne |
| --- | --- | ---: |
| Metric tonne | t, tonne, tonnes, metric ton, metric tonnes | 1 |
| Kilogram | kg, kgs, kilogram, kilograms | 1,000 |
| Gram | g, gram, grams | 1,000,000 |

The unit check ignores case. Ambiguous units such as “ton” and unknown weights such as “box” do not qualify. The API multiplies the USD price per tonne by the LKR rate for an LKR purchase and divides by the number of invoice units per tonne. It subtracts this reference from the invoice unit price. The percentage is 100 times the difference divided by the reference.

Integer arithmetic preserves all decimal places through the calculation. Monetary fields are decimal strings. Only the percentage is rounded to two places, with ties away from zero. A positive difference means the purchase price is above this historical reference. Monthly averages cannot establish overcharging, savings or causation. Multiplying two monthly averages can differ from averaging daily converted values.

## Use the API

Use a signed-in session. Start with `GET /api/invoices/verified/:id` to obtain the current revision and the actual line-item ID, which can be zero. The ID may differ from the row’s screen position. Use `GET /api/market/series` to choose explicit snapshot IDs.

| Request | Behaviour |
| --- | --- |
| `GET /api/market/comparisons/:id/:revision/:rowId` | Check eligibility or read a comparison. Optional query parameters are `commodity` and `fx`, each a 64-character snapshot ID. Omit `fx` for USD. |
| `PUT /api/market/mappings/:id/:revision/:rowId` | Confirm eligibility for this verified row using the five fields below. A later confirmation replaces the decision on that revision. |
| `DELETE /api/market/mappings/:id/:revision/:rowId` | Revoke this row’s confirmation. Returns HTTP 204. |

Both writes require the application origin. A fictional example of a confirmation body follows.

```json
{
  "product": "primary-unalloyed-aluminium-ingot",
  "purityPercent": 99.7,
  "marketComparable": true,
  "priceBasisComparable": true,
  "evidence": "Fictional certificate A confirms purity. Reviewed terms exclude freight and tax and match the quoted market basis."
}
```

The API returns the purchase, source reference, month, confirmation and missing field names. A matched response includes source metadata, original observations, unit conversion, reference price, difference and percentage. For example, request `?commodity=<aluminium-snapshot>&fx=<rate-snapshot>` for LKR.

| Status | Meaning |
| --- | --- |
| `matched` | The selected inputs support a comparison. Display source names, units, month, currency and limitations beside the result. |
| `internal-history` | An external comparison is unsuitable or incomplete. The history contains earlier verified purchases with the same normalised description, unit and currency. |
| `unavailable` | No suitable external comparison or earlier matching purchase was found. Show the reason and any missing fields. |

History can include other suppliers. It excludes the target invoice, same-day and later purchases, credits and incomplete rows. Matching normalises Unicode and whitespace and preserves case. Treat the rows as candidates for checking product and pack equivalence. The API supplies no inferred savings or substitute benchmark.

For `confirmation-required`, check the evidence before confirming. For `commodity-snapshot-required` or `fx-snapshot-required`, select a release. A reason ending in `-month-missing` identifies a gap in the selected release. Invalid parameters or incompatible series return HTTP 400. A missing session returns 401. A foreign, removed or reopened invoice, absent row or unknown requested snapshot returns 404. An outdated revision of a currently verified invoice returns 409.

### Review changes

The migration adds `product_mappings`, keyed by upload, review revision and line-item ID. Writes lock the upload and recheck current verification before persisting the signed-in reviewer, timestamp and decision. Reopening removes the verified row from consideration. Re-verification needs a fresh confirmation. Deleting the review revision also removes its mapping. This step leaves the original extraction, verified fields and existing analytics snapshots untouched.

## Reproduce the checks

Run from the repository root with the API built from this branch. Set the Compose project and port to your local demo. The isolated MySQL test creates temporary tables on one connection for a fictional purchase. Its test-only single-invoice lookup avoids a MySQL temporary-table limitation. The live HTTP suite checks the application’s normal owner-scoped invoice lookup.

```powershell
npm.cmd --prefix apps/api test
$project = 'invoice-phase1-check'
Get-Content -Raw apps/api/test/comparison.mysql.cjs | docker compose -p $project exec -T api node -
$env:APP01_TEST_URL = 'http://127.0.0.1:18086'
try {
    node --test --test-name-pattern=market apps/api/test/access.test.cjs
} finally {
    Remove-Item Env:APP01_TEST_URL
}
```

### Demonstrate the feasibility example

In [the local catalogue](http://127.0.0.1:18086/api/market/series), choose the World Bank release dated 2 December 2026 and the CBSL January 2026 bulletin from the [source pilot](MARKET_DATA.md). Supply the two IDs to the temporary-table test. The test reads those market snapshots, creates a fictional LKR invoice and checks confirmation, revocation and re-verification without changing any saved invoice.

```powershell
$aluminium = Read-Host 'World Bank snapshot ID'
$rate = Read-Host 'CBSL snapshot ID'
Get-Content -Raw apps/api/test/comparison.mysql.cjs | docker compose -p $project exec -T api node - $aluminium $rate
```

The fictional 15 January 2026 purchase of 500 kg at LKR 1,100/kg produced a reference of LKR 972.9331822/kg and a difference of LKR 127.0668178/kg (+13.06%) with those releases. These figures check the calculation. They are separate from extraction accuracy and from actual procurement outcomes.

With the Phase 4.4 migration installed, the isolated test also saves a [private market report](MARKET_INSIGHTS.md#save-and-export-a-market-report) in a temporary table, checks account isolation, revokes the live confirmation and verifies the original evidence in the export before deleting the test copy.
