# Build plan

Project: AI-Powered Invoice Analysis and Market Insights System

Planning began on 9 November 2026 and was rebased on 26 November 2026. At the student's request, the active internal build window is 26 November–16 December 2026 inclusive. Official report and viva dates remain unconfirmed. The approved scope is retained.

Current evidence: annotated DocILE acquisition, training profiling, a 12-invoice fitting-only pilot and provisional grouped splits are prepared. Duplicate/layout audits and usage-condition records remain open. No model training or application implementation is complete. The main laptop has an i7-1165G7, about 16 GB RAM and Iris Xe graphics; the second has an i5-10210U, 16 GB RAM and an MX130 with 2 GB VRAM. No hosted GPU has been arranged.

Use [the three-week schedule](THREE_WEEK_SCHEDULE.md) for target dates and [the setup guide](DATASET_AND_COMPUTE.md) for access and compute decisions. Data access is established; target dates remain conditional on a successful training pilot and the remaining dependencies.

## Deliverables

1. A reproducible comparison of an OCR/rules baseline and fine-tuned LayoutLMv3, with shared OCR inputs, unseen-layout evaluation, line-item micro-F1, separate header-field results, time, memory and uncertainty reporting.
2. A web application supporting upload, extraction, review, corrections, verification, saved analysis, prompts and follow-ups, manual chart controls, report export, matched market context and source-invoice drill-down.
3. A report, experiment records, error analysis, working demonstration and local demonstration backup.

The application and research support one another. A usable application alone does not answer the extraction questions. A positive accuracy improvement is a hypothesis, not a condition for a valid project result.

## Repository structure

Decision: use the existing `dileeka1998/ai-invoice-analysis-market-insights` GitHub repository. The canonical local path is `C:\Users\dilee\dilee_repos\ai-invoice-analysis-market-insights`. Keep three application boundaries inside it. The structure below is proposed; application folders will be created when their implementation starts.

```text
ai-invoice-analysis-market-insights/
  apps/
    web/                    Browser interface and saved analysis canvas
    api/                    Permissions, records, verification and financial calculations
    ai/                     OCR integration, extraction jobs and prompt interpretation
  contracts/                Request, response, prediction and command schemas
  research/
    data/                   Acquisition and preprocessing scripts, not dataset files
    baseline/               OCR/rules extraction
    layout-aware/           Fine-tuning and inference
    evaluation/             Scoring, bootstrap intervals and resource measurements
    experiments/            Configurations and permitted run summaries
  tests/                    Integration and end-to-end checks
  docs/                     Setup, decisions, tasks, experiment protocol and demo guide
  README.md
```

The AI application may contain separate extraction and command modules. Do not create additional network services unless there is a demonstrated need. Different languages or deployment environments do not require different GitHub repositories. Model weights, datasets, private invoices, tokens, local databases, generated caches and secret configuration stay outside Git history. Commit acquisition instructions, safe configuration examples and only artefacts that may be shared under their terms.

Why one repository:

- A change to an extraction response can update the AI service, API and interface in one reviewed change.
- A single version identifies the whole demonstration and corresponding experiment scripts.
- One issue list and shared setup guide reduce coordination work for a student project.
- Each application can still have its own dependencies, environment and deployment.

Separate repositories become useful if independent teams, access restrictions or release ownership require them. None has been established here. Start with one repository and maintain clear module boundaries.

## Phases and milestone evidence

The order is based on dependencies. Some tracks overlap as indicated. The linked three-week schedule assigns internal target dates, conditional on dataset access and computing feasibility, without assuming a supervisor-approved scope reduction.

| Phase | Main work | Evidence needed to complete the phase |
| --- | --- | --- |
| 0. Confirm resources and decisions | Dates, dataset access, licences, computing resources and implementation choices | Recorded dates or explicit assumptions; access status; hardware inventory; initial cost limits; decision record |
| 1. Data and research pilot | Inspect eligible invoices and annotations; load OCR; execute a model; define scoring and splits | Small pilot outside the final evaluation portion; field mapping; prediction example; disjoint split manifests; written protocol |
| 2. Baseline and core workflow | Develop OCR/rules; build upload, extraction jobs, correction and verification | Development-set baseline; upload-to-verified-record demonstration; failure handling and source links |
| 3. Layout-aware extraction and long invoices | Fine-tune LayoutLMv3; implement row grouping, overlapping chunks and duplicate merging | Reproducible model run; development results; checks for boundary omissions, false merges and duplicate rows |
| 4. Analysis canvas and market context | Verified-only financial summaries; charts, manual changes, saved state, exports and matched historical indicators | A saved canvas updates correctly; chart values lead to source records; unsuitable benchmarks are identified |
| 5. Natural-language commands | Integrate the Needle candidate; approved tools; context and argument validation | Prompts and follow-ups update the same analysis state; ambiguity and unsupported requests handled; secondary test set results |
| 6. Freeze and final evaluation | Freeze models, rules, workload and budgets; score reserved data; analyse results | Raw predictions; scoring outputs; paired document-bootstrap intervals; latency, memory, failures and error categories |
| 7. Completion and viva | End-to-end checks; setup documentation; final report; demo and backup | Reproducible setup, completed report, demonstration recording and rehearsed backup procedure |

Baseline development and core application work can run alongside each other after contracts are defined. Canvas development can use clearly marked fictional development records while extraction matures; such records must never replace invoice benchmark evidence. Command interpretation comes after deterministic analysis commands work. Write the report and preserve evidence throughout every phase.

## First working application path

Build this complete path early:

1. An authorised user uploads a supported document.
2. The application creates a processing job with a visible status.
3. Extraction returns fields and line items with source page/position information.
4. The user sees the source document and predictions, corrects values and verifies the record.
5. A spending summary uses verified records and links back to contributing invoices.

This milestone establishes integration before advanced chart controls or prompt interpretation. It is an implementation sequence, not a reduction of the approved feature scope.

## Decisions required before substantial coding

| Decision | What to record | Current status |
| --- | --- | --- |
| Dates | Final report date, viva date and actual available development period | Rebased internal build target: 26 November–16 December; official assessment dates unconfirmed |
| Dataset | Access status, permitted usage, invoice selection and target annotation coverage | Archive downloaded and training pilot prepared; usage-condition record and remaining audits pending |
| Computing | CPU, RAM, GPU/VRAM, local or hosted execution and spending limit | Both laptop specifications recorded; training backend/pilot, hosted access and budget still unresolved |
| OCR | Shared experiment inputs; candidate use of DocILE precomputed OCR; engine/configuration for new uploads | Pilot decision, not a confirmed implementation |
| Application tools | Web interface, API, persistence, file storage, charting and local development setup | Not selected by this plan |
| Extraction output | Field labels, values, source positions, line-item groups, confidence semantics and failures | Define in Phase 1 |
| Execution | Job lifecycle, timeouts, retry/idempotency behaviour and service interfaces | Define before workflow integration |
| Commands | Allowed actions and argument schemas; saved-state updates and clarification rules | Define before NLP integration |

Needle remains a supporting candidate until its local pilot validates the intended commands. LayoutLMv3 remains the proposed research model. Keep selection decisions and their evidence in a decision log.

## Research requirements

- Select eligible invoice documents with suitable annotations. Do not treat every business document as an invoice.
- Use the released training portion for training and a fixed development portion for tuning. Reserve the evaluation portion in advance. Use layout groups and duplicate checks to prevent leakage, and record any departure from the proposal before final testing.
- Define the primary unseen-layout subset before observing its final scores. Report familiar-layout results separately. Keep pilot documents outside the reserved evaluation portion.
- Freeze label mapping, text normalisation, matching, thresholds, workload, resource budgets and failed-document handling before final evaluation. Do not tune against final evaluation results.
- Both methods receive the same OCR inputs and use the same labels and scoring. Score raw extraction predictions before human correction.
- Primary measure: DocILE line-item recognition micro-F1, using its field-type, location and row-assignment matching. Report header-field recognition and text-value accuracy separately. Do not substitute generic row-count accuracy for benchmark scoring.
- Design the task-specific prediction components and row grouping explicitly; the base LayoutLMv3 checkpoint is not a finished line-item extractor.
- Long-document handling must preserve page and source coordinates. Test chunk-boundary errors, repeated predictions, missed items and legitimate identical-looking rows. Similar descriptions alone are not evidence of a duplicate.
- Report paired score differences and document-level bootstrap 95% confidence intervals. An interval crossing zero indicates uncertainty, not project failure.
- Record warm-up, hardware, workload size, median/high-percentile latency and peak RAM/VRAM as applicable. Separate extraction-only and end-to-end measurements and document training cost.
- If a model or rule changes after final evaluation, record it as a new experiment version; do not present repeated tuning against that evaluation set as an independent final test.
- Maintain a separate held-out command set for tool/argument accuracy, follow-ups, spelling/grammar perturbations, unsupported requests and latency. Prevent development examples from leaking into its reported results.

## Application requirements

- Retain extracted predictions, corrections and verified records as distinguishable states, with an audit history. Define what happens to verification when a record is edited again.
- Failed or unsupported documents must not appear as complete successful results. Check file type, size, readability, page handling and access permissions.
- Financial calculations run in application code over verified records, using decimal-safe amounts and explicit currencies. Mixed-currency totals require an explicit conversion policy.
- Prompt interpretation produces approved structured commands. Validate permissions, arguments, dates, filters and referenced canvas state. Do not execute unrestricted model-generated database queries.
- Prompts and manual controls modify the same saved canvas state. Refreshes and follow-ups must not silently discard filters or change scope.
- Every chart value must resolve to the underlying verified records and source invoice.
- Historical market comparisons require a suitable product/grade, unit, currency and period. Show source and dates. If there is no valid match, state that rather than manufacturing a benchmark.
- Market context does not establish causation and does not provide forecasts or investment advice.
- Keep access controls, protected transport, safe logs, backup/restore and deletion in the implementation tasks.

Scope excludes payment execution, tax compliance, full accounting reconciliation, a complete ERP system, investment advice and market/price forecasting.

## Tracking work

Start with `TASKS.md` as the local source of truth. The repository is created. Next, create one issue per task and retain these task IDs. Link dependencies and completion evidence. Use one GitHub Project board with Backlog, Ready, In progress, Blocked, Review and Done.

Use area labels: research, web, api, ai, data, testing and documentation. Track phase, priority and the provisional target date from the three-week schedule, clearly distinguished from official deadlines. Keep no more than one large implementation task active at a time; split tasks that cannot produce a reviewable result within a small working session or two.

A task is Done when its acceptance criterion is demonstrated, relevant checks pass, code or documentation is recorded and evidence is linked. Code existing without a demonstrated behaviour is not completion evidence. Research results may be negative or uncertain and still meet their acceptance criteria.

GitHub Projects supports boards, tables, roadmaps and issue/PR integration: https://docs.github.com/en/issues/planning-and-tracking-with-projects/learning-about-projects/about-projects

## First actions

1. Define the shared extraction/workflow contracts and confirm the training environment; work against the rebased schedule while confirming official assessment dates.
2. Run the labelled model pilot and record supported labels, execution time and memory. The data-only pilot is already prepared.
3. Define shared document, prediction, verification and command contracts.
4. Reserve data and freeze the initial experimental protocol.
5. Select implementation tools and continue workflow setup in the new repository while preparing the dataset pilot. Use explicit mock development payloads where needed, then validate the contracts against the real annotations before research training.
