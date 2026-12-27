# APP-12 · Historical market data

Phase 4.1 prepares monthly reference data for the verified invoice workspace. An operator imports a release from local files. The NestJS API lets signed-in users look up the publisher, unit, coverage and exact value for a specified snapshot and month. The database retains the imported observations for offline demonstrations. Invoice verification, analytics totals and saved reports are unchanged. Matching products to prices and adding a market panel are later phases.

## Source decisions

| Series | Measure | Permitted interpretation in this pilot |
| --- | --- | --- |
| `wb-aluminium` | World Bank Pink Sheet monthly nominal USD per metric tonne | LME high-grade unalloyed primary ingots with at least 99.7% purity. The definition changes from cash prices to settlement prices in 2005. Check the basis before comparing periods. |
| `cbsl-lkr-per-usd` | Central Bank of Sri Lanka (CBSL) monthly average LKR per USD | The Rs./USD row under period averages in the International Finance table of an English Monthly Economic Indicators bulletin. Exclude end-month, forward and bank buying or selling rates. |

The [World Bank commodity page](https://www.worldbank.org/en/research/commodity-markets) publishes monthly workbooks and dated bulletins. Check the **Description** sheet for the grade and pricing basis. The [December 2026 bulletin](https://thedocs.worldbank.org/en/doc/74e8be41ceb20fa0da750cda2f6b9e4e-0050012026/related/CMO-Pink-Sheet-December-2026.pdf#page=2) provides a second format for checking the most recent months.

The [CBSL exchange-rate page](https://www.cbsl.gov.lk/en/rates-and-indicators/exchange-rates) lists several distinct measures. Its automated spreadsheet download returned HTTP 403 during the pilot. For this version, transcribe checked values from one bulletin per CSV. The [January 2026 bulletin](https://www.cbsl.gov.lk/sites/default/files/cbslweb_documents/statistics/mei/MEI_202601_e.pdf#page=23) provides two January observations in table 30 on page 23. The intervening months are absent.

**Use and attribution.** The [World Bank dataset terms](https://www.worldbank.org/ext/en/legal/terms-conditions/datasets) require attribution and describe third-party restrictions. Recheck LME and CBSL permissions before redistributing data or publishing exports. The pilot accessed sample observations without a paid API key. Future availability and reuse rights remain open. Keep downloaded and transcribed data, prepared JSON and database dumps out of Git. The repository tests construct fictional data.

## Run the import locally

Use PowerShell from the repository root with Python 3.10 or later. The preparation script uses the standard library. Run the [local application](APPLICATION_FOUNDATION.md) with the MySQL store and an API built from this branch. Startup applies the additive migration. Use the Compose project name for your running instance throughout. The commands below use the existing local demo project.

```powershell
$project = 'invoice-phase1-check'
$dir = '.local-data/market'
New-Item -ItemType Directory -Path $dir -Force | Out-Null
docker compose -p $project ps
```

### Prepare the Pink Sheet

Download the official **Monthly prices** workbook. Keep the original file for each release because the provider can replace the file at the same URL. Use the actual UTC retrieval day. When reprocessing archived data, set `$retrieved` to the original retrieval date.

```powershell
$retrieved = [DateTime]::UtcNow.ToString('yyyy-MM-dd')
$book = "$dir/pink-sheet-$retrieved.xlsx"
$url = 'https://thedocs.worldbank.org/en/doc/74e8be41ceb20fa0da750cda2f6b9e4e-0050012026/related/CMO-Historical-Data-Monthly.xlsx'
if (!(Test-Path -LiteralPath $book)) {
    Invoke-WebRequest -Uri $url -OutFile $book -TimeoutSec 60 -ErrorAction Stop
}
$prices = python tools/prepare_market_data.py wb-aluminium $book --retrieved $retrieved
if ($LASTEXITCODE -ne 0) { throw 'Check the workbook and release date.' }
$prices | docker compose -p $project exec -T api node dist/market/import.js --check
```

The reader finds **Monthly Prices** by worksheet relationship and **Aluminum** by its heading. It checks the nominal USD context, unit, release date and commodity definition. A workbook layout, provider URL or definition change warrants review before import. Only use trusted provider files. The preparation tool does not evaluate Excel formulas.

### Prepare a CBSL bulletin

Create a UTF-8 file named `.local-data/market/MEI_202601_e.csv` from the two period averages in the cited January bulletin. The exact header is `month,lkr_per_usd`. Use one row per observed month in `YYYY-MM` format, a comma, then the positive decimal rate without separators. Use a decimal point and omit missing months. Check each value against the PDF. The tool validates format and direction labels but cannot independently verify a transcription.

```powershell
$retrieved = [DateTime]::UtcNow.ToString('yyyy-MM-dd')
$rates = python tools/prepare_market_data.py cbsl-lkr-per-usd "$dir/MEI_202601_e.csv" --bulletin MEI_202601_e.pdf --retrieved $retrieved
if ($LASTEXITCODE -ne 0) { throw 'Check the CSV and bulletin filename.' }
$rates | docker compose -p $project exec -T api node dist/market/import.js --check
```

Use the actual English bulletin filename. The accepted forms are `MEI_YYYYMM_e.pdf` and `MEI_YYYYMM_er.pdf`. The issue month identifies the edition, not an exact publication day. The source checksum covers the transcribed CSV. Retain the cited PDF privately for audit.

### Apply a checked release

The check prints an ID, first and last months, count and missing months between those endpoints. Inspect the period and coverage before applying. To import only one series run just its command. The CLI reads one prepared JSON object on standard input. Never accept prepared imports from untrusted users.

```powershell
$prices | docker compose -p $project exec -T api node dist/market/import.js --apply
$rates  | docker compose -p $project exec -T api node dist/market/import.js --apply
```

**Storage.** The migration registers the publishers in `market_sources` and the two definitions in `market_series`. The importer validates the release, then writes one `market_snapshots` record and all its `market_observations` in a single transaction. Amounts use `DECIMAL(24,10)`. Input values must be positive decimal strings with up to 14 integer and 10 fractional digits. Invalid dates, duplicate periods and out-of-release months fail the entire import.

**Revisions.** The snapshot ID includes the format version, series, release label, source URL, SHA-256 of the input file and sorted observations. An identical import returns `unchanged` and retains the original retrieval date. Revised files create separate snapshots even when only the source bytes change. A checksum identifies file contents and does not establish authenticity. Never combine observations from successive releases without an explicit selection policy.

## Inspect the imported data

Sign in to the local demo, then open [the series catalogue](http://127.0.0.1:18086/api/market/series) in the same browser. Change the port for another installation.

- `GET /api/market/series` lists each series and its releases. An unpopulated MySQL series has a null snapshot. The fictional in-memory store returns an empty list.
- `GET /api/market/snapshots/<snapshot>/2026-01` returns the requested month and the source metadata. Substitute the 64-character snapshot ID from the catalogue. The amount is a decimal string. When the observation is missing, `available` is false and `value` is null. No earlier month or alternative release is substituted.
- Invalid IDs or periods return HTTP 400. Unknown snapshots return 404. Both endpoints require a session and send `Cache-Control: no-store`. All signed-in accounts on the local instance share these reference data. There is no HTTP import route. Keep private supplier or invoice data out of these files.

## Verification and handoff

On 27 December 2026 the local pilot imported 803 aluminium observations from January 1960 to November 2026, using the 2 December release. The two checked CBSL observations were January 2025 and January 2026. The API reproduced the January 2026 values from both sources and reported April 2025 as missing in that bulletin. A second import of each source returned `unchanged`.

```powershell
python -m unittest discover -s tests -p test_prepare_market_data.py -v
npm.cmd --prefix apps/api test
Get-Content -Raw apps/api/test/market.mysql.cjs | docker compose -p $project exec -T api node -
$env:APP01_TEST_URL = 'http://127.0.0.1:18086'
try {
    node --test --test-name-pattern=market apps/api/test/access.test.cjs
} finally {
    Remove-Item Env:APP01_TEST_URL
}
```

The MySQL check uses fictional values in connection-local temporary tables with the same columns and primary keys. It confirms that a revised release preserves the earlier value, repeated imports create no duplicates, decimals round-trip exactly, gaps remain unavailable and a failed observation insert rolls back the snapshot. Closing the connection removes the temporary tables.

The live HTTP check uses the fictional demo account. It checks each imported snapshot against its coverage. For a manual cross-check, compare the January price with the [February 2026 Pink Sheet](https://thedocs.worldbank.org/en/doc/74e8be41ceb20fa0da750cda2f6b9e4e-0050012026/related/CMO-Pink-Sheet-February-2026.pdf#page=2) and the rate with the corresponding CBSL bulletin.

[Phase 4.2](MARKET_COMPARISONS.md) checks the verified purchase, reviewer confirmation and selected monthly sources before calculating a difference. It can show earlier purchases when a benchmark is unsuitable. Monthly averages provide context only. They cannot establish a supplier's pricing decision or future costs.
