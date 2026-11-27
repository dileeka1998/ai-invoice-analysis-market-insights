# Three-week build schedule

Rebased on 26 November 2026 at the student's request. The active working window is **26 November–16 December 2026 inclusive**, a total of 21 calendar days. The target is a working local application, reproducible research evidence, final report draft and tested demonstration by the end of 16 December.

This internal build target does not confirm or extend the official report or viva deadline. Those dates remain to be confirmed. The approved feature scope is retained. The previous 9–29 November plan is archived at [history/THREE_WEEK_SCHEDULE_2026-11-09.md](history/THREE_WEEK_SCHEDULE_2026-11-09.md).

## Starting position

Completed preparation carries forward: repository and initial push, annotated archive acquisition/integrity check, training-data profile, 12-invoice fitting-only pilot and provisional grouped split manifests. The full content-duplicate and cross-release audits remain unfinished. No model training, baseline extraction implementation or web application is complete. The progress record dated 26 November preserves the evidence before this schedule reset.

## Weekly outcomes

| Week | Dates | Target outcome |
| --- | --- | --- |
| 1 | 26 Nov–2 Dec | Shared contracts, viable model-training environment, development baseline and first upload-to-verification flow |
| 2 | 3–9 Dec | Fine-tuned extraction and long-document handling; complete saved canvas, market context, prompt/follow-up integration and development checks |
| 3 | 10–16 Dec | Frozen evaluations, error analysis, integration fixes, report and recorded/local demonstration backup |

## Work targets and completion evidence

| Target dates | Work | Task IDs | Reviewable result |
| --- | --- | --- | --- |
| 26–27 Nov | Shared output/workflow contracts, application-tool decisions, compute and usage conditions | DATA-03; RES-02 to RES-05 | Versioned schemas and fictional examples; selected tools; training environment/budget decision; setup records |
| 27–29 Nov | Model forward/backward pilot, duplicate/layout audits and experiment protocol | DATA-02; DATA-04; DATA-05 | Measured step time/memory; audited manifests; label/scoring/workload rules recorded before final testing |
| 28 Nov–2 Dec | OCR/rules and core upload, processing, correction, verification and storage | BASE-01 to BASE-02; APP-01 to APP-06 | Development baseline and a complete invoice-to-verified-summary demonstration |
| 30 Nov–5 Dec | Fine-tuning, row grouping, overlapping chunks, duplicate merging and workflow integration | MODEL-01 to MODEL-05 | Reproducible checkpoint; valid row groups; tested chunk boundaries and source locations |
| 3–7 Dec | Verified-data calculations, charts, manual controls, saved state, reports and source drill-down | CANVAS-01 to CANVAS-04 | Analysis restores and updates correctly; exported and displayed totals trace to source invoices |
| 5–9 Dec | Suitable historical market comparisons; validated prompt tools and follow-ups | MARKET-01 to MARKET-02; NLP-01 to NLP-03 | Source/date/unit/currency matching; prompts and manual controls update one state; ambiguity/rejection handling |
| 10–12 Dec | Freeze all methods, score reserved extraction data and held-out commands, analyse uncertainty/resources/errors | EVAL-01 to EVAL-04; NLP-04 | Versioned predictions, scores, paired intervals, timing/memory records and error analysis |
| 13–15 Dec | Integration fixes, access/failure checks, setup and backup tests; complete report and demo materials | QA-01 to QA-02; DOC-02; DEMO-01 | A reproducible local release, report, recording and backup procedure |
| 16 Dec | Protected final verification and rehearsal buffer | QA-02; DEMO-01 | Smoke check from setup instructions, report consistency check, tested demo and backup |

DOC-01 continues every day. PLAN-02 (GitHub issues/board) should be completed alongside repository setup on 26–27 November; it must not delay the research pilot. RES-01 remains open until official dates are known.

Application and research tasks overlap after their contracts are agreed. Keep one primary coding task active, while documented training jobs may run in the background. Fictional development fixtures may support interface work but cannot replace the invoice benchmark. Preserve raw predictions separately from corrected and verified records.

## Dependency checkpoints

- **27 Nov:** Shared contract examples and application-tool decisions are reviewable. Record a realistic training route and whether hosted processing is permitted. No paid resource is assumed or started by this plan.
- **29 Nov:** Demonstrate a successful labelled model training step and record its time/memory. Finish the split audits and experimental protocol. If compute is unavailable, resolve that dependency immediately rather than assuming integrated graphics will be sufficient.
- **2 Dec:** Demonstrate upload → extraction → correction → verification → source-linked summary, and reproduce development baseline scores.
- **5 Dec:** Demonstrate trained row-grouped predictions and long-invoice boundary/merging checks on development data.
- **9 Dec:** Complete development checks for the approved workflow and record exact method/configuration versions for freeze.
- **12 Dec:** Research results and error evidence are available for the final report.
- **16 Dec:** Setup, report and demonstration evidence agree with what actually works.

If a checkpoint is missed, record the blocker and revise task estimates with the student. Scope changes require explicit discussion; they are not assumed to have supervisor approval. The dates are working targets, not a guarantee that all dependencies will resolve in time.

## Evaluation protection

EVAL-01 must finish before final predictions are scored. Freeze labels, methods, thresholds, failure handling, workload and resource budgets. Do not use the reserved evaluation portion to select training settings. Record raw predictions before user corrections and report header fields separately from line-item micro-F1.

After final scoring, interface fixes can continue without changing the evaluated extractor. If extraction methods change, record a new experiment version and the evaluation limitation; do not silently tune against the held-out results. Report writing and evidence collection continue throughout, not only during the final week.
