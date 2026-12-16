# MODEL-02 LayoutLMv3 fine-tuning and development scoring

[Stage index](progress/README.md) | [Project README](../README.md)

MODEL-02 fine-tunes the MODEL-01 invoice head and LayoutLMv3 encoder on fitting invoices. It saves a private checkpoint, reloads that checkpoint to predict a tuning sample, and scores the saved predictions with the DATA-05 evaluator. The scripts check the archive and prepared split fingerprints against the DATA-04 audit before opening invoice content. [Model setup](MODEL_INVOICE_EXTRACTION.md) · [Frozen splits](progress/DATA-04.md) · [Scoring protocol](EVALUATION_PROTOCOL.md)

## Setup

Use PowerShell from the repository root. Prepare the private DocILE data and the frozen DATA-04 manifests. The DATA-02 environment runs training and inference. The DATA-05 environment runs the pinned DocILE scorer. [DATA-04 setup](progress/DATA-04.md#setup) · [DATA-05 setup](progress/DATA-05.md#set-up-the-scoring-environment)

The CPU recipe uses batch size one, four threads, AdamW at `5e-5`, gradient clipping at 1.0, and BIO class weights of 1 for Outside and 12 each for Begin and Inside. The fitting order uses seed 20261208. The tuning sample uses seed 20261209 and selects by OCR token length before opening tuning annotations. Only single-page invoices that fit within 512 text tokens are used. This keeps the run within the MODEL-01 input path until MODEL-03 adds windowing.

## Reproduce the bounded run

```powershell
.\.venv-data02\Scripts\python.exe -m research.model.train_invoice_model train --steps 48 --minutes 15 --threads 4
```

The command reports the private run directory. Set `$run` to that path and run the prediction and scoring commands:

```powershell
$run = '.local-runs/model02/<published-run-directory>'
.\.venv-data02\Scripts\python.exe -m research.model.train_invoice_model predict --run-dir $run --documents 40 --threads 4
.\.venv-data05\Scripts\python.exe -m research.evaluation.score_invoice_model --run-dir $run
```

Prediction and scoring publish separate folders inside the run. The training checkpoint remains available if either downstream phase fails. Completed outputs are protected from overwrite. The primary sample score uses the official row-aware LIR matcher on tuning invoices with at least one selected gold line-item field. Header scoring uses all 40 sampled invoices.

## Recorded bounded run

The model completed 48 updates on 48 fitting invoices in 175.5 seconds. Peak CPU process memory was 4.37 GiB. The checkpoint reloaded successfully and produced 40 valid tuning extraction records. Two tuning invoices had no selected gold line-item fields, leaving 38 for LIR.

| Task | LayoutLMv3 micro-F1 | BASE-02 micro-F1 on the same invoices | LayoutLMv3 precision | LayoutLMv3 recall |
| --- | ---: | ---: | ---: | ---: |
| KILE headers | 23.03% | 37.65% | 16.38% | 38.78% |
| LIR line items | 22.00% | 12.66% | 13.53% | 58.94% |

The model produced 780 false-positive line-item fields, so increasing line-item precision remains a development goal. These are results for the fixed single-page tuning sample. The reserved evaluation invoices remain outside the run.

## Run a longer training job manually

When you are ready to run a longer job, start with a budget of 300 fitting updates or 60 minutes:

```powershell
.\.venv-data02\Scripts\python.exe -m research.model.train_invoice_model train --steps 300 --minutes 60 --threads 4
```

Each `train` command initializes from the pinned base checkpoint and publishes a new run. The timer is checked between updates. The runner checks its CPU peak working set after each update against a 6 GiB budget. To compare the longer run with the bounded run, use its new directory and keep `--documents 40` for the same tuning sample.

### Recorded 300-update run

The manual run completed 300 updates on 300 distinct fitting invoices in 945.2 seconds, with a peak CPU process working set of 4.62 GiB. The checkpoint reloaded and produced 40 valid tuning records. Both model runs used the same ordered tuning sample, and the fitting and tuning samples were disjoint.

| Task | Tuning invoices | BASE-02 micro-F1 | 48-update micro-F1 | 300-update micro-F1 |
| --- | ---: | ---: | ---: | ---: |
| KILE headers | 40 | 37.65% | 23.03% | 54.96% |
| LIR line items | 38 | 12.66% | 22.00% | 38.78% |

Line-item precision rose from 13.53% to 27.77%. The 300-update model produced 133 true positives, 346 false positives, and 74 false negatives for LIR. These results describe the fixed single-page tuning sample. Two invoices had no selected gold line-item fields and were excluded from LIR scoring.

## Private outputs

| Location inside the run | Contents |
| --- | --- |
| `invoice-model.safetensors` | Fine-tuned model weights for the invoice encoder and BIO classifiers |
| `training.json` | Checkpoint and archive fingerprints, versions, seed, resource budget, and training summary |
| `fitting_ids.json` and `losses.json` | Exact fitting sample and per-update loss |
| `predictions/` | Tuning sample membership and original validated extraction records |
| `scoring/` | Development metrics, per-document counts, and failure examples |

The checkpoint and reports stay under the Git-ignored `.local-runs/model02/` directory.

## Checkpoint-length study

This development experiment compares 300, 600, and 1,200 CPU fitting updates. All three use the original MODEL-02 recipe, pinned base weights, seed, fitting order, and cached DocILE OCR. The longer runs start from the base weights and reproduce the first 300 fitting steps with the same recipe. They publish independent checkpoints. The trainer uses eligible single-page fitting invoices within the original token limit. The study verifies that at least 1,200 fitting pages are eligible.

Score all 527 frozen tuning invoices with the MODEL-04 windowed decoder and the existing DocILE matcher. Keep the frozen cutoffs at 0.80 for headers and 0.00 for line items. The report records overall and per-field precision, recall, F1, and TP/FP/FN counts. Compare the checkpoints by tuning LIR micro-F1. The original EVAL-02 unseen-layout results remain separate.

### Smoke results

A two-update checkpoint was trained, saved, reloaded, and scored alongside the existing 300-update checkpoint on the same three tuning invoices. The wrapper verified their archive and OCR inputs and generated two compatible reports. The two-update smoke checkpoint scored 0.00% and the 300-update checkpoint scored 40.51% line-item F1 on this diagnostic sample. The smoke scores verify the workflow and do not select a checkpoint.

### Run the full development study manually

Run one command at a time from the repository root. The 300-update command reuses the existing reference checkpoint. The others start fresh training runs. PowerShell shows separate progress bars for training updates, saved predictions, and scored invoices. A stage can briefly stay at 0 while loading the checkpoint or opening the archive. Inference on all 527 tuning documents and longer training can each exceed five minutes.

```powershell
.\tools\run_layoutlmv3_checkpoint_study.ps1 -Updates 300
.\tools\run_layoutlmv3_checkpoint_study.ps1 -Updates 600
.\tools\run_layoutlmv3_checkpoint_study.ps1 -Updates 1200
```

To check the progress display without repeating the full 300-update evaluation, run `.\tools\run_layoutlmv3_checkpoint_study.ps1 -Updates 300 -Smoke`. It uses three tuning invoices and writes a separate smoke report.

The 600- and 1,200-update training caps are 90 and 150 minutes. These are stop limits. If a later step fails, reuse the finished training directory with `-Checkpoint`. If windowed predictions also finished, pass `-WindowRun` with its printed directory to resume scoring directly. The script fails before inference when training did not reach the requested update count.

Each command prints a path to `checkpoint-study-scores.json`. Compare the three full reports with the DATA-05 environment.

```powershell
.\.venv-data05\Scripts\python.exe -m tools.layoutlmv3_checkpoint_study compare $score300 $score600 $score1200
```

Set the three variables to the paths from the corresponding runs. The comparison rejects reports with different tuning membership, training recipes, or scoring settings. Keep all private checkpoint and score files under the existing ignored run directories.

### Full development results

All three runs predicted the same 527 tuning invoices. Of those, 490 were eligible for line-item scoring. The longer runs had identical fitting-ID order through the shorter runs' final updates.

| Updates | LIR micro-F1 | Precision | Recall | TP | FP | FN |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 300 | 30.34% | 23.47% | 42.88% | 2,573 | 8,390 | 3,427 |
| **600** | **40.74%** | **30.23%** | 62.45% | 3,747 | 8,647 | 2,253 |
| 1,200 | 36.55% | 25.61% | **63.82%** | 3,829 | 11,124 | 2,171 |

The 600-update checkpoint won by the specified development LIR micro-F1 criterion, gaining 10.40 percentage points over 300 updates. The 1,200-update run added 82 true positives and 2,477 false positives relative to 600 updates. Gross unit price had the largest false-positive increase, from 623 to 3,979. The development scores select a candidate for unseen-layout evaluation. They do not establish an unseen-layout gain.

### Follow-up on unseen layouts

The 600-update candidate was pinned before opening any fresh evaluation data. The private lock at .local-runs/layoutlmv3-checkpoint-study/candidate-600.json records the checkpoint, the three development report hashes, the decoder and confidence settings, and the original rules baseline.

The local annotated archive contains 500 release-validation invoices. All 338 that meet the original eligibility criteria were already scored in EVAL-02. There are zero unused eligible validation invoices in the local archive. A repeat on those 91 unseen-layout invoices would be a retrospective comparison.

For independent confirmation, use a fresh annotated holdout with layout and source groups disjoint from the development sets and earlier evaluations. Compare the two pinned methods on the same cached OCR, using the same four line-item labels and DocILE matcher. Report the paired difference and uncertainty on the new workload. DocILE's separate official test set is another route, subject to access and its external scoring protocol. Report any official test scores under that protocol. [DocILE test-set guide](https://github.com/rossumai/docile#predictions-format-and-running-evaluation)

### Retrospective replay on the original unseen layouts

The replay uses the frozen 600-update checkpoint with the original MODEL-04 decoder and confidence policy. It runs one model pass on the original 91 unseen-layout IDs. The scorer reuses the rules files from EVAL-02, verifies them against their original attempts, and reproduces their per-invoice counts before reporting the paired result. Comparisons use the official row-aware matcher, the same four LIR labels, and 10,000 paired bootstrap samples. The original 300-update report provides the second reference point.

To repeat from the repository root, run inference and then score its printed private directory. A fitting-only smoke replay exercises the same path before using the 91 invoices.

```powershell
.\.venv-data02\Scripts\python.exe -m tools.layoutlmv3_retrospective infer
$run = '.local-runs/layoutlmv3-checkpoint-study/<retrospective-run-from-console>'
.\.venv-data05\Scripts\python.exe -m tools.layoutlmv3_retrospective score --run-dir $run
```

All 91 model predictions completed. The 83 LIR-eligible invoices contributed 728 gold fields. The scorer reproduced the original rules counts exactly.

| Method | LIR micro-F1 | Precision | Recall | TP | FP | FN |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Frozen OCR + rules | 34.96% | 63.08% | 24.18% | 176 | 103 | 552 |
| Original LayoutLMv3, 300 updates | 34.08% | 26.48% | 47.80% | 348 | 966 | 380 |
| LayoutLMv3, 600 updates | **36.22%** | 27.89% | 51.65% | 376 | 972 | 352 |

The gain was 1.27 percentage points over rules, with a paired 95% interval of −16.72 to +23.92 points. The gain over the 300-update checkpoint was 2.14 points, with a paired interval of −0.83 to +5.40 points. The largest field-level improvement over the 300-update model was quantity F1, from 45.71% to 57.32%. Gross amount F1 fell from 42.48% to 39.05%.

The previous EVAL-02 run remains the original benchmark record. This replay measures the new checkpoint on the same workload. See the [official blind-test report](results/official-docile/README.md) for the separate official comparison.

### Official DocILE blind test

The blind test uses the separate `test.zip` archive. From a local interactive PowerShell terminal, check your existing DocILE token, then run the downloader without `--check` to save the ZIP. The hidden prompt keeps the token out of the command line. The downloaded archive stays under the ignored `.local-data/docile/` directory. [Official dataset download instructions](https://github.com/rossumai/docile#download-the-dataset)

```powershell
py -m tools.download_docile_test --check
py -m tools.download_docile_test
```

The downloaded ZIP was verified locally. It contains all 1,000 PDFs with compatible cached OCR and zero IDs in common with the local train or validation release. Its annotation files contain page metadata with empty field and line-item sections, so local F1 scoring is unavailable. After the ZIP passes its integrity check, export both methods on the same documents and cached OCR. Run the full export manually. It checks that the 1,000 official test IDs are disjoint from the local training and validation IDs. The candidate remains frozen at 600 updates. The files include only the four selected line-item types and their source geometry, row IDs, and scores. The export omits text because the primary LIR metric uses localization. A two-invoice fitting smoke run is available with `--smoke`.

```powershell
.\.venv-data02\Scripts\python.exe -m tools.docile_blind_export
```

The exporter saves both JSON files in a fresh private directory and performs no submission. The official test annotations are held by the evaluator. Use the competition portal to check whether you can submit both methods and obtain the zero-shot LIR breakdown. Compare the two files under the same portal protocol. The portal's label coverage may differ from our restricted-label local evaluation. A paired confidence interval requires per-document results, if available. [Official LIR task](https://rrc.cvc.uab.es/?ch=26&com=tasks) · [Official prediction format](https://github.com/rossumai/docile#predictions-format-and-running-evaluation)

#### Recorded official results

The [official DocILE report](results/official-docile/README.md) records all portal F1 and AP scores, defines the layout slices, and documents the score limitations. The [local DocILE report](results/local/docile.md) records the checkpoint study and local evaluations.
