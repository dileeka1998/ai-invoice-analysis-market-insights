# Task list

Project: AI-Powered Invoice Analysis and Market Insights System

Updated: 26 November 2026. The personal GitHub repository is created and its first commit has been pushed. This local task list has not yet been converted to GitHub issues or a Project board.

Internal build targets are in THREE_WEEK_SCHEDULE.md. The annotated archive has been downloaded by the student and its integrity passed. The token has not been shared with the assistant. A 12-invoice fitting-only pilot and provisional split manifests are prepared; validation annotations remain unopened. Both laptops have been identified, but the fine-tuning pilot and any hosted GPU remain unconfirmed. DATASET_AND_COMPUTE.md contains the local download and hardware guidance.

Active build target: **26 November–16 December 2026**. The earlier schedule is archived. The dated Word progress report remains unchanged as a historical checkpoint.

## Current review task

**DATA-03 — Define prediction and workflow contracts** is in Review. Version 0.1.0 schemas, eleven fictional examples, field-mapping notes, reference validators, raw DocILE export and tests are prepared. Start with [CONTRACT_REVIEW.md](CONTRACT_REVIEW.md). User review is pending; no commit or push has been made.

Raw extraction predictions remain separate from normalised review values and append-only correction/verification history. Both methods share the format. This is not a completed extractor, API or model-training environment. DATA-02 is the following technical milestone once the contract choices are reviewed.

Status values: Backlog, Ready, In progress, Blocked, Review, Done. Ready means the task can begin, not that its external inputs have been confirmed. Dependencies list required predecessor tasks; independent work may proceed concurrently.

Priority: Immediate = resolve first; Core = required research/application work; Supporting = integration, assessment and completion work. Supporting does not mean excluded from the approved scope.

## Planning

| ID | Task | Status | Completion evidence |
| --- | --- | --- | --- |
| PLAN-01 | Review approved scope and create a phased local task list | Done | BUILD_PLAN.md and this file |
| PLAN-02 | Convert tasks to GitHub issues and create the project board | Backlog | Repository exists; each task has an issue link; board shows status and phase |

## Phase 0 — Resources and decisions

| ID | Task | Priority | Status | Depends on | Acceptance criterion |
| --- | --- | --- | --- | --- | --- |
| RES-01 | Confirm report/viva dates and assign milestone dates | Immediate | In progress | — | Internal targets rebased to 26 Nov–16 Dec; official report/viva dates still need confirmation |
| RES-02 | Confirm DocILE access and applicable usage terms | Immediate | In progress | — | Archive access/download confirmed; token kept out of Git; applicable usage/hosted-processing terms still need recording |
| RES-03 | Inventory compute and set a cost limit | Immediate | In progress | — | Laptop hardware recorded; training environment, compatibility pilot and spending limit remain to be confirmed |
| RES-04 | Select application tools and record the reasons | Core | Ready | — | Interface, API, storage, charts and development choices documented; account for known hardware and validate research contracts after DATA-01 |
| RES-05 | Set up the single code repository and local setup guide | Core | In progress | — | Personal repository and first push complete; planning/downloader migrated; ignore rules added; application environment still needs setup |

## Phase 1 — Data and research pilot

| ID | Task | Priority | Status | Depends on | Acceptance criterion |
| --- | --- | --- | --- | --- | --- |
| DATA-00 | Download and verify annotated training/validation archive | Immediate | Done | — | Student download and ZIP check passed; archive present; no validation annotations inspected |
| DATA-01 | Inspect a small eligible invoice subset and label coverage | Immediate | Done | DATA-00 | DATA_PILOT.md and private profile document eligibility, field inventory and page/row coverage; representative pilot PDFs reviewed |
| DATA-02 | Load shared OCR and run a LayoutLMv3 pilot | Immediate | Backlog | DATA-01, RES-03 | Words/positions load correctly; model executes; output example, timing and memory recorded; no final evaluation data used |
| DATA-03 | Define prediction and workflow contracts | Core | Review | DATA-01 | v0.1.0 draft schemas, 11 fictional examples, mappings, semantic validation and raw DocILE adapter prepared; user review pending; no commits |
| DATA-04 | Create split manifests and check layout/duplicate leakage | Core | In progress | DATA-01 | Provisional grouped fit/tune manifests and all validation IDs reserved; pilot disjointness checked; content-duplicate and cross-release audits remain before freeze |
| DATA-05 | Write the scoring and measurement protocol | Core | Backlog | DATA-02, DATA-03, DATA-04 | Primary/secondary metrics, matching, text normalisation, failures, workload, resource budgets and bootstrap procedure defined |

## Phase 2 — Baseline and core workflow

| ID | Task | Priority | Status | Depends on | Acceptance criterion |
| --- | --- | --- | --- | --- | --- |
| BASE-01 | Implement keyword/position rules for header fields | Core | Backlog | DATA-02, DATA-03, DATA-04 | Development invoices produce contract-compliant field predictions with source coordinates |
| BASE-02 | Implement line-item grouping and baseline scoring | Core | Backlog | BASE-01, DATA-05 | Descriptions, quantities and prices grouped into rows; development scores and failure examples reproducible |
| APP-01 | Set up application/service boundaries and permissions | Core | Backlog | RES-05, DATA-03 | Applications start locally; authorised access and cross-record access restrictions demonstrated |
| APP-02 | Implement document upload and processing jobs | Core | Backlog | APP-01 | Supported files create idempotent jobs; status, timeouts and unsupported-file failures are visible |
| APP-03 | Connect extraction and persistent records | Core | Backlog | APP-02, BASE-02 | A submitted document produces stored fields/rows and source positions; raw predictions retained separately |
| APP-04 | Build source-side review and corrections | Core | Backlog | APP-03 | User sees original pages and uncertain/missing values; can edit fields/rows; changes are recorded |
| APP-05 | Implement verification state and audit behaviour | Core | Backlog | APP-04 | Extracted, corrected and verified states distinguishable; editing verified data has defined behaviour; history retained |
| APP-06 | Demonstrate the first complete workflow | Core | Backlog | APP-05 | Upload → extraction → correction → verification → verified-only supplier summary with invoice link |

## Phase 3 — Layout-aware extraction and long invoices

| ID | Task | Priority | Status | Depends on | Acceptance criterion |
| --- | --- | --- | --- | --- | --- |
| MODEL-01 | Implement task-specific labels, output components and row grouping | Core | Backlog | DATA-02, DATA-03, DATA-05 | Model predictions map to chosen header/line-item fields and valid line-item IDs; coordinate alignment demonstrated |
| MODEL-02 | Fine-tune LayoutLMv3 on training data | Core | Backlog | MODEL-01, DATA-04 | Checkpoint revision, seed, settings, training budget and development results recorded |
| MODEL-03 | Process full invoices using bounded overlapping chunks | Core | Backlog | MODEL-01 | Every supported page scheduled; chunks respect input limits and preserve source coordinates; parameters documented |
| MODEL-04 | Merge predictions and test long-document errors | Core | Backlog | MODEL-02, MODEL-03 | Boundary omissions, duplicate predictions, false merges and genuine repeated purchases checked on development examples |
| MODEL-05 | Integrate the learned extractor into the same workflow | Core | Backlog | MODEL-04, APP-06 | Both extraction methods use a compatible interface; failures/status/source links remain consistent |

## Phase 4 — Canvas and market context

| ID | Task | Priority | Status | Depends on | Acceptance criterion |
| --- | --- | --- | --- | --- | --- |
| CANVAS-01 | Build deterministic verified-only analysis commands | Core | Backlog | APP-05 | Supplier/period totals match known examples; decimal-safe amounts, dates and currency rules enforced |
| CANVAS-02 | Build charts and manual controls | Core | Backlog | CANVAS-01 | Filters and chart settings update the selected analysis without creating unrelated states |
| CANVAS-03 | Save/reopen workspaces and export reports | Core | Backlog | CANVAS-02 | Saved filters/chart settings restore correctly; exported report matches the saved analysis and records its context |
| CANVAS-04 | Implement chart-to-invoice drill-down | Core | Backlog | CANVAS-02 | Selected chart values resolve to exactly the contributing verified records and source documents |
| MARKET-01 | Pilot and ingest suitable historical market/rate sources | Core | Backlog | DATA-01 | Terms, source, retrieval date, periods, currencies and units recorded; accessible sample series validated |
| MARKET-02 | Implement matched comparisons and unavailable states | Core | Backlog | MARKET-01, CANVAS-01 | Matching policy enforced; source/date/unit/currency shown; unsuitable comparisons rejected; no forecasts or causal claims |

## Phase 5 — Natural-language commands

| ID | Task | Priority | Status | Depends on | Acceptance criterion |
| --- | --- | --- | --- | --- | --- |
| NLP-01 | Define allowed command schemas and create a development/held-out command set | Core | Backlog | CANVAS-01, DATA-03 | Commands, argument validation, ambiguous cases and split examples documented; spelling/grammar perturbations included |
| NLP-02 | Pilot Needle and integrate validated tool calls | Core | Backlog | NLP-01, RES-03 | Pinned candidate executes locally; output validated and authorised; calculations remain in application code |
| NLP-03 | Connect prompts, follow-ups and manual controls to one saved state | Core | Backlog | NLP-02, CANVAS-03 | Supplier/date/chart follow-ups update the intended canvas; ambiguity requests clarification; unsupported actions rejected |
| NLP-04 | Run the secondary command evaluation | Supporting | Backlog | NLP-03 | Held-out tool/argument accuracy, follow-up handling, robustness, rejection behaviour and latency reported separately from extraction |

## Phase 6 — Final evaluation

| ID | Task | Priority | Status | Depends on | Acceptance criterion |
| --- | --- | --- | --- | --- | --- |
| EVAL-01 | Freeze methods, workload, budgets and scoring before final testing | Core | Backlog | BASE-02, MODEL-04, DATA-05 | Versioned rules/checkpoints/configs locked; final split and failure policy unchanged by observed final scores |
| EVAL-02 | Run both extraction approaches on reserved invoices | Core | Backlog | EVAL-01 | Raw predictions and DocILE scoring outputs retained; line-item micro-F1, headers and text accuracy reported separately |
| EVAL-03 | Measure paired differences, bootstrap intervals and resources | Core | Backlog | EVAL-02 | Document-level intervals, median/high-percentile latency, peak memory, hardware and training/inference costs recorded |
| EVAL-04 | Analyse errors and research-question answers | Core | Backlog | EVAL-03 | Unseen/familiar layouts separated; missed fields, wrong rows, duplicates, chunk boundaries and failures explained without overstating results |

## Phase 7 — Completion and viva

| ID | Task | Priority | Status | Depends on | Acceptance criterion |
| --- | --- | --- | --- | --- | --- |
| QA-01 | Check the complete verified-data and prompt workflow | Supporting | Backlog | MODEL-05, CANVAS-03, CANVAS-04, MARKET-02, NLP-03 | End-to-end upload, correction, verification, canvas, prompts, exports and source tracing demonstrated with meaningful checks |
| QA-02 | Check access, failures, backups and reproducible setup | Supporting | Backlog | QA-01 | Access boundaries, invalid files, processing failures, safe logging, backup/restore and setup from instructions demonstrated |
| DOC-01 | Maintain implementation, decision and experiment notes | Core | In progress | — | Updated throughout development; commits/runs and screenshots linked to task evidence |
| DOC-02 | Complete final report and supporting artefacts | Supporting | Backlog | EVAL-04, NLP-04, QA-02 | Methods, results, limitations, architecture, setup and permitted reproducibility files align with the delivered application |
| DEMO-01 | Prepare recording, local backup and viva rehearsal | Supporting | Backlog | DOC-02 | Demo works without live external dependencies; backup is tested; questions rehearsed using actual results |

## Daily routine

1. Select the highest-dependency Ready task. Record the task ID in the branch or commit once the repository exists.
2. Move it to In progress; keep its acceptance criterion visible.
3. Record evidence and relevant checks; then move to Review or Done.
4. If blocked, record the concrete missing input and continue independent work. Do not silently alter the data plan or approved scope.
5. Update decisions, experiment records and report notes before ending the session.
