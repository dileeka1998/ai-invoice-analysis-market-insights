# Implementation progress

[Project README](../../README.md) · [Results index](../results/README.md)

This index links implementation stages to their delivered code, runnable examples, tests and remaining boundaries. Each stage guide describes technical work that another developer can inspect and reproduce.

| Stage | Delivered work | Run and test guide |
| --- | --- | --- |
| DATA-03 | Shared extraction and review schemas, semantic validation, raw DocILE export, fictional fixtures and automated tests | [DATA-03 Shared extraction and review contracts](DATA-03.md) |
| DATA-04 | DocILE split and duplicate audits, frozen unseen-layout and familiar-layout evaluation manifests | [DATA-04 DocILE split audit and evaluation manifests](DATA-04.md) |
| DATA-05 | Draft comparison protocol and fictional scorer check | [DATA-05 Scoring protocol and DocILE scorer check](DATA-05.md) |
| BASE-01 | OCR and position rules for six header fields | [BASE-01 Header baseline and fitting pilot](../HEADER_BASELINE.md) |
| BASE-02 | OCR line-item grouping and development scoring | [BASE-02 Line-item baseline and development scoring](../LINE_ITEM_BASELINE.md) |
| MODEL-01 | LayoutLMv3 invoice labels, field head, and spatial row grouping | [MODEL-01 LayoutLMv3 invoice labels and extraction records](../MODEL_INVOICE_EXTRACTION.md) |
| MODEL-02 | Bounded LayoutLMv3 fine-tuning, checkpoint reload, and development scoring | [MODEL-02 LayoutLMv3 fine-tuning and development scoring](../MODEL_FINE_TUNING.md) |
| MODEL-03 | Full-PDF inference with overlapping token windows and source provenance | [MODEL-03 LayoutLMv3 inference with overlapping windows](../MODEL_WINDOWED_INFERENCE.md) |
| MODEL-04 | Boundary recovery, exact duplicate detection, and cross-page row reconciliation | [MODEL-04 Reconciliation of windowed invoice predictions](../MODEL_RECONCILIATION.md) |
| EVAL-01 | Frozen evaluation settings, tuning cutoffs, and fitting resource checks | [EVAL-01 Freeze the invoice extraction experiment](../EVALUATION_FREEZE.md) |
| EVAL-02 | Paired reserved-invoice extraction runner, DocILE scoring, and private runtime logs | [EVAL-02 Reserved DocILE extraction comparison](../RESERVED_EXTRACTION_EVALUATION.md) |
| EVAL-03 | Paired bootstrap interval, descriptive slice comparisons, and CPU resource measurements | [EVAL-03 Paired uncertainty and CPU resource results](../PAIRED_EVALUATION_ANALYSIS.md) |
| EVAL-04 | Error diagnostics on the frozen results and answers to the extraction research questions | [EVAL-04 Error analysis and research answers](../EXTRACTION_ERROR_ANALYSIS.md) |
| APP-01 | React workspace, NestJS authentication and record permissions, and MySQL persistence | [APP-01 Local application foundation](../APPLICATION_FOUNDATION.md) |
| APP-02 | Invoice uploads, owner-scoped jobs, and an OpenUI job brief | [APP-02 Invoice uploads and processing jobs](../INVOICE_UPLOAD_JOBS.md) |
| APP-03 | CPU OCR worker, persistent extracted fields and line items, and source coordinates | [APP-03 Invoice extraction worker](../../services/extraction/README.md) |
| APP-04 | Side-by-side source review, field and row corrections, and revision history | [APP-04 Source-side invoice review](../INVOICE_REVIEW.md) |
| APP-05 | Explicit verification and reopening tied to a saved review revision and actor | [APP-05 Verification](../INVOICE_REVIEW.md#app-05-verification) |
| APP-08 | Verified spending, volume and unit prices with charts, tables and shared filters | [APP-08 Analytics dashboard and API](../ANALYTICS_ENGINE.md) |
| APP-09 | Local OpenUI canvas with report selection, ordering and a fallback view | [APP-09 Customize the report canvas](../ANALYTICS_ENGINE.md#customize-the-report-canvas) |
| APP-10 | Invoice and line-item drill-down with revision checks and a read-only source preview | [APP-10 Trace a value to its invoices](../ANALYTICS_ENGINE.md#trace-a-value-to-its-invoices) |
| APP-11 | Private MySQL snapshots, restored filters and report panels, and printable HTML exports | [APP-11 Saved analytics workspaces](../ANALYTICS_ENGINE.md#save-reopen-and-export-a-workspace) |
| APP-12 | Monthly aluminium prices and Sri Lankan exchange rates with source records, versioned imports and explicit gaps | [APP-12 Historical market data](../MARKET_DATA.md) |
| APP-13 | Reviewer-confirmed aluminium comparisons, precise unit and currency conversion, and internal purchase history | [APP-13 Compare verified purchases](../MARKET_COMPARISONS.md) |
| APP-14 | Live OpenUI market comparison, release coverage, price charts, reviewer evidence and purchase history | [APP-14 Market insights](../MARKET_INSIGHTS.md) |
| APP-15 | Private market snapshots, reviewer evidence and PDF, Excel, CSV and HTML downloads | [APP-15 Save and export a market report](../MARKET_INSIGHTS.md#save-and-export-a-market-report) |

Model execution and full benchmark scoring are separate stages. The DATA-03 examples and tests run without private data or model weights. Passing them establishes contract consistency, not extraction accuracy.
