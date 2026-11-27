# Three-week build schedule

Requested duration: three weeks. Working window: 9–29 November 2026 inclusive, with a complete local build and demonstration targeted for the end of 29 November. This is a planning target, not a confirmed report or viva deadline. No supervisor-approved change to scope is assumed.

## Target milestones

| Target dates | Work | Task IDs | Reviewable result |
| --- | --- | --- | --- |
| 9–10 Nov | Request DocILE, verify compute, select tools, establish repository and preliminary contracts | RES-01 to RES-05; start DATA-03 | Request submitted by student; hardware/compute decision; local setup; documented mock interfaces |
| 10–12 Nov | Dataset and model pilot, eligible labels, splits, protocol and baseline | DATA-01 to DATA-05; BASE-01; start BASE-02 | Real annotated pilot outside final evaluation; model executes; supported fields and row-grouping approach recorded |
| 11–15 Nov | Finish baseline and implement upload, extraction jobs, review, corrections and verification | BASE-02; APP-01 to APP-06 | A real invoice passes through the complete verification workflow; development baseline scores reproducible |
| 13–18 Nov | Fine-tuning, long-document chunks, merging and model integration | MODEL-01 to MODEL-05 | Reproducible trained checkpoint, row-aware predictions and development error checks |
| 16–20 Nov | Verified-only summaries, charts, saved canvas, manual controls and source drill-down | CANVAS-01 to CANVAS-04 | Saved analysis restored and edited correctly; chart values resolve to contributing invoices |
| 18–22 Nov | Market matching, report export completion, Needle commands and follow-ups | MARKET-01 to MARKET-02; NLP-01 to NLP-03 | Suitable historical comparison; prompt/manual edits update one state; invalid commands handled |
| 23–25 Nov | Freeze methods and run extraction/command evaluations | EVAL-01 to EVAL-04; NLP-04 | Scores, uncertainty, resource records and errors linked to frozen versions |
| 26–29 Nov | Integration fixes, privacy/access/failure checks, reproducible setup, report and demo | QA-01 to QA-02; DOC-02; DEMO-01 | Stable local build, completed evidence, report and tested demo backup |

DOC-01 continues daily. Research training jobs can execute while application work proceeds; the student should keep one primary coding task active and record background jobs explicitly. Application setup must not wait for DocILE approval. Fictional records may support interface development, but cannot serve as the invoice benchmark.

## Early dependency checks

- **End of 10 Nov:** Is the access request submitted? Is a candidate training environment available? Are the chosen tools and initial interfaces documented? If access is pending, continue application and baseline scaffolding and record the dependency.
- **End of 12 Nov:** Has a real annotated pilot and a forward/backward model step succeeded? Record actual step time and memory before estimating training duration. If access or compute is still unavailable, escalate the dependency to the supervisor and arrange an authorised alternative; do not silently substitute receipts or remove the experiment.
- **End of 15 Nov:** Demonstrate upload to verification. Check remaining task estimates against the 29 Nov target.
- **End of 18 Nov:** Confirm row-grouped model predictions and long-invoice handling work on development data. Final data remains reserved.
- **End of 22 Nov:** Complete development-only checks. Freeze all extraction methods and the protocol before final scoring.

The dates are ambitious for one student. Early data and compute access determine whether they are achievable. Keep an explicit record if dependencies force a date change. Do not report incomplete features or development-data results as final evidence.

## Final evaluation protection

Use 23–25 Nov for the first final runs only after EVAL-01 is complete. Later interface fixes may proceed without changing extraction methods. If an extraction change is required after seeing final results, version it and document the evaluation limitation rather than silently tuning against the holdout.
