# AI-Powered Invoice Analysis and Market Insights System

The approved final-year development project combines a controlled invoice-extraction experiment with a web application for verification and traceable spending analysis.

## Technical documentation

- [Shared contracts](contracts/README.md): prediction structures, review workflow, validation and raw DocILE export.
- [Field mappings](docs/FIELD_MAPPING.md): invoice labels, value types and normalisation distinctions.
- [Dataset and compute setup](docs/DATASET_AND_COMPUTE.md): private DocILE acquisition and environment guidance.
- [Data pilot](docs/DATA_PILOT.md): eligibility, provisional split rules, annotation coverage and research limitations.
- The [scoring and measurement protocol](docs/EVALUATION_PROTOCOL.md) defines the planned comparison and reporting rules.
- The [results index](docs/results/README.md) explains the metrics and links to the local and official test reports.

## Demo walkthrough

Follow a fictional invoice through OCR, extraction, and review in the [invoice processing demo](docs/demo/README.md).

## Additional features

See [Additional features](docs/ADDITIONAL_FEATURES.md) for improvements to the invoice workspace and how to use them.

## Run the local application

APP-01 includes the React workspace, NestJS API, and MySQL database. The [application foundation guide](docs/APPLICATION_FOUNDATION.md) explains how to start the local Compose stack, sign in with either fictional account, and verify invoice permissions. The Python extraction worker boundary is documented under [services/extraction](services/extraction/README.md).

APP-02 adds the [invoice upload and job workflow](docs/INVOICE_UPLOAD_JOBS.md), including a read-only OpenUI brief for queued uploads.

APP-03 adds [local OCR extraction and persistent invoice records](services/extraction/README.md), with source page numbers and a read-only result in Uploads.

APP-04 adds [source-side invoice review and corrections](docs/INVOICE_REVIEW.md), including page highlights and correction history.

APP-06 adds [extraction selection and comparison](docs/APP_ENSEMBLE.md).
Both ensemble options run the organizer models locally. Enhanced adds numbered table recovery.
One chosen result enters review.

APP-07 connects the [verified invoice register and supplier totals](docs/VERIFIED_INVOICES.md) to saved reviews.
Use **Invoices** to inspect verified records, check exclusions and open the source behind a supplier total.

APP-08 adds the [Analytics dashboard and API](docs/ANALYTICS_ENGINE.md) for supplier and monthly spending, invoice volume and gross unit price observations.
Choose **Analytics** to filter verified invoices by supplier, currency and issue date, compare charts with exact tables and inspect exclusions.

APP-09 adds a [customizable OpenUI report canvas](docs/ANALYTICS_ENGINE.md#customize-the-report-canvas). In **Analytics**, choose **Customize** to show, hide or reorder reports while keeping the current filters.

APP-10 links [chart and table values to verified invoices](docs/ANALYTICS_ENGINE.md#trace-a-value-to-its-invoices). Select a bar or amount, then **View source** to inspect the original document and its recorded field location.

APP-11 adds [private saved analytics workspaces](docs/ANALYTICS_ENGINE.md#save-reopen-and-export-a-workspace). Save a filtered dashboard, reopen its original figures and panel order, or download a printable HTML report. **Use live data** applies the same settings to current verified invoices.

APP-12 adds [historical market data](docs/MARKET_DATA.md). Import monthly World Bank aluminium prices and manually checked CBSL rates into versioned MySQL snapshots. The signed-in API exposes the source, coverage and exact monthly values for a specified release.

APP-13 adds [reviewer-confirmed market comparisons](docs/MARKET_COMPARISONS.md). Compare a verified aluminium ingot purchase with a selected monthly reference, inspect missing prerequisites or review earlier matching purchases. The guide includes an isolated demonstration with a fictional invoice.

APP-14 adds [Market insights](docs/MARKET_INSIGHTS.md) to live Analytics. Select a verified row, inspect its source, explore a release and confirm or revoke a supported match.

APP-15 adds [private market reports](docs/MARKET_INSIGHTS.md#save-and-export-a-market-report). Save the purchase outcome and chart, reopen the read-only snapshot or download a report. Market reports and analytics workspaces offer PDF by default, plus Excel, CSV and HTML.

## Implementation progress

See the [stage index](docs/progress/README.md) for delivered work and reproducible checks.

- [DATA-03 Shared extraction and review contracts](docs/progress/DATA-03.md): what was implemented, environment setup, example commands, tests and expected outcomes.
- [DATA-04 DocILE split audit and evaluation manifests](docs/progress/DATA-04.md) covers the frozen subsets, audit commands, and expected results.
- [DATA-05 Scoring protocol and DocILE scorer check](docs/progress/DATA-05.md) covers scorer setup, run commands, and expected results.

## Download the research dataset

From this repository in an interactive PowerShell terminal, run:

```powershell
py .\research\data\download_docile.py
```

Paste the token only at the hidden prompt. The archive is saved to the Git-ignored `.local-data/docile/` folder. See the dataset/compute guide for details.

## Validate the contracts

With the contract-validation environment prepared as described in the contract guide:

```powershell
.\.venv-contracts\Scripts\python.exe -m contracts.validate --examples
.\.venv-contracts\Scripts\python.exe -m unittest discover -s tests -v
```

These checks use fictional records. They do not train a model or establish extraction accuracy. Model weights, restricted datasets, credentials and local run outputs stay outside Git.
