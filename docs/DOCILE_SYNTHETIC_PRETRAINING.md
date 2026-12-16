# DocILE synthetic-pretraining comparison

Both runs use our LayoutLMv3 invoice head, the same cached DocILE OCR, and the same real fitting-invoice order. Both initialize the invoice head with the same seed. The control loads the organizers' DocILE-only unsupervised backbone. The second arm loads the backbone immediately after their supervised synthetic stage. The comparison holds our row grouping, confidence cutoffs and scorer fixed.

The 30-epoch synthetic stage is already represented in the released checkpoint. This experiment measures transfer from those weights into our extraction pipeline. The organizers' final supervised checkpoint is a separate published reference. [Organizer checkpoints](https://github.com/rossumai/docile/tree/main/baselines#download-checkpoints-and-predictions) · [Upstream training recipe](https://github.com/rossumai/docile/blob/main/baselines/NER/run_training.sh)

## 1. Download the official archives

Run from the app repo in an interactive PowerShell terminal. Enter your DocILE token at the hidden prompt. Add `--check` if you want to see the advertised download sizes first.

```powershell
py -B -m tools.download_docile_pretraining
```

The two archives are stored under `.local-data/docile/pretraining`. The loader selects `layoutlmv3_pretraining.ckpt` for the control and the **187500** synthetic-stage weights for the second arm. It requires a matching tensor for every parameter in our backbone. If the official ZIP layout differs, extract the documented weights locally and pass `--weights <path>` to the Python `check` and `train` commands.

## 2. Run the two one-update checks

```powershell
.\tools\run_docile_pretraining_study.ps1 -Smoke
```

The runner first verifies both checkpoint layouts, then runs one optimizer update and saves a distinct checkpoint for each arm. Both must use the same fitting invoice. Skip the full run if a compatibility check fails and keep its terminal output.

## 3. Train and score both arms

```powershell
.\tools\run_docile_pretraining_study.ps1 -Updates 300
```

Allow the run to finish manually. It trains both arms, checks the exact fitting IDs and their order, and scores all 527 tuning invoices with the existing DocILE scorer. It prints both LIR micro-F1 values and their difference. Save the two `Private run artifacts:` and `Private score:` paths. These are development results.

If the full run stops after training, reuse each printed checkpoint directory:

```powershell
.\tools\run_layoutlmv3_checkpoint_study.ps1 -Updates 300 -Checkpoint '<checkpoint directory>'
```

Compare previously saved score files with:

```powershell
.\.venv-data05\Scripts\python.exe -B -m tools.docile_pretraining_study compare `
  --unsupervised '<unsupervised checkpoint-study-scores.json>' `
  --synthetic '<synthetic checkpoint-study-scores.json>'
```

## 4. Export after development selection

Freeze the chosen updates and settings before running the official test. To measure the synthetic-stage effect on official zero-shot layouts, export both arms with the same chosen update count. The output is a local prediction file for Task 2. Repeat with a distinct output directory per arm.

```powershell
.\.venv-data02\Scripts\python.exe -B -m tools.docile_pretraining_study export `
  --run-dir '<completed checkpoint directory>' `
  --output '.local-runs/docile-pretraining-official/unsupervised'
```

This export uses all 1,000 official invoices and omits the recovery variants in both arms. Submit the generated `layoutlmv3-lir.json` manually under distinct method names. Record full-test and zero-shot LIR F1 separately. This is a follow-up on the previously scored official set.

## 300-update development results

Both runs loaded all 212 backbone tensors from their designated official checkpoint and used the same fitting-invoice order and tuning workload. All 527 tuning invoices were processed. The line-item comparison covers the 490 eligible invoices.

| Metric | Unsupervised | Unsupervised + synthetic |
| --- | ---: | ---: |
| LIR micro-F1 | 16.02% | **26.27%** |
| Precision | 10.40% | 19.26% |
| Recall | 34.83% | 41.32% |
| True positives | 2,090 | 2,479 |
| False positives | 17,998 | 10,391 |
| False negatives | 3,910 | 3,521 |

The synthetic-stage initialization gained **10.25 percentage points** and improved F1 for all four line-item fields. Description F1 remained low at 8.50%, even after description false positives fell from 10,497 to 3,830. The matched comparison measures the effect of synthetic initialization at 300 supervised updates on tuning invoices.

- Unsupervised score: `.local-runs/model04/model04-32c3f56fdaa24c5a8344c17005cc9a33/checkpoint-study-scores.json`
- Synthetic score: `.local-runs/model04/model04-bfd867e21a034bd1b2c8bc2b5088bc40/checkpoint-study-scores.json`

## Checkpoint selection for the official follow-up

| Updates | Unsupervised | Unsupervised + synthetic | Synthetic-stage gain |
| --- | ---: | ---: | ---: |
| 300 | 16.02% | **26.27%** | +10.25 pp |
| 600 | 16.73% | 25.62% | +8.89 pp |

The 600-update pair reproduced the synthetic-stage advantage on the same tuning set. The synthetic arm scored highest at 300 updates. The selected official pair uses 300 updates in both arms to keep the supervised training budget matched. The local plan pins each checkpoint and tuning report, the official archive fingerprint, and the common LIR cutoff.

```powershell
$plan = Get-Content '.local-runs/docile-pretraining-official/matched-300-plan.json' -Raw | ConvertFrom-Json
foreach ($arm in @('unsupervised', 'synthetic')) {
  & .\.venv-data02\Scripts\python.exe -B -m tools.docile_pretraining_study export `
    --run-dir $plan.arms.$arm.checkpoint_directory `
    --output ".local-runs/docile-pretraining-official/300-$arm"
  if ($LASTEXITCODE -ne 0) { throw "Export failed for $arm." }
}
```

Submit the resulting JSON files separately to Task 2. Compare their zero-shot LIR F1 with each other for the synthetic-stage effect, and with the existing **7.17%** OCR + rules reference. The test was previously scored with other methods. Report these as official follow-up submissions.

## Official full-test results

The portal's Task 2 default view reported the following scores on 15 December 2026. Both submissions used the frozen 300-update pair and covered all 1,000 official test invoices. [Official Task 2 results](https://rrc.cvc.uab.es/?ch=26&com=evaluation&task=2)

| Initialization | LIR F1 | AP | Precision | Recall |
| --- | ---: | ---: | ---: | ---: |
| Unsupervised | 15.25% | 5.23% | 11.17% | 24.03% |
| Unsupervised + synthetic | **25.73%** | **10.62%** | **23.35%** | **28.64%** |

Synthetic pretraining improved full-test F1 by **10.48 percentage points** in this matched comparison, consistent with the **10.25-point** tuning gain at 300 updates. The earlier 600-update model with amount recovery remains our highest full-test entry at **31.26%**. That entry uses a different initialization, update budget, and post-processing. The zero-shot scores for the new pair are pending.

## Comparison with the organizers' baseline

The organizers' **69.06%** official full-test F1 comes from their final trained model. Our synthetic arm transferred the earlier backbone into a freshly initialized four-field extraction head and trained for 300 updates. The organizers' recipe also learns line-item membership, reorders OCR words into reading order, and merges predicted fields within line items. Their published recipe specifies a 750-epoch supervised schedule. [Baseline results](https://github.com/rossumai/docile/tree/main/baselines#lir) · [Model and grouping design](https://arxiv.org/html/2302.05658#S5.SS1) · [Training recipe](https://github.com/rossumai/docile/blob/main/baselines/NER/run_training.sh)

Scoring the organizers' released predictions on the same 500 annotated validation documents reproduced **68.11%** micro-F1 over all annotated LIR labels. Filtering both predictions and gold annotations to our four fields gave **71.46%**. Those four fields account for 6,336 of 10,643 validation annotations (59.53%). With perfect predictions for only those fields and zero false positives, the theoretical full-label validation F1 ceiling is **74.63%**. This ceiling is specific to the validation label distribution. The restricted evaluation demonstrates substantial room to improve on the four-field task itself.

### Diagnose row assignment on the same validation invoices

Export the frozen 300-update synthetic checkpoint on all 500 inspected validation invoices. Score its predictions and the organizers' released predictions on the same four fields. The standard score requires correct row membership. The row-free diagnostic keeps the same localization and field-type matching and drops the row constraint. A five-invoice smoke run is available with `infer --smoke`.

```powershell
$run = '.local-runs/docile-validation-row-study/full-' + (Get-Date -Format 'yyyyMMdd-HHmmss-fff')
.\.venv-data02\Scripts\python.exe -B -m tools.docile_validation_row_study infer --output $run
if ($LASTEXITCODE -eq 0) {
  .\.venv-data05\Scripts\python.exe -B -m tools.docile_validation_row_study score `
    --predictions $run --output "$run/score.json"
}
```

The report records per-invoice true positives, false positives, and false negatives for both scoring modes and both models. The row-free gain indicates how many predictions localization can recover once row assignment is ignored. The remaining difference to the organizers under row-free scoring includes differences in field recognition, box localization, and prediction precision.

### Diagnose field localization and confidence

Reuse the saved validation predictions to score all four fields and count location near misses. This runs without model inference.

```powershell
$run = '.local-runs/docile-validation-row-study/full-20261215-063238-448'
.\.venv-data05\Scripts\python.exe -B -m tools.docile_validation_row_study score `
  --predictions $run --output "$run/field-diagnostics.json" --diagnose-fields
```

The near-miss diagnostic keeps strict row-free matches and tries to pair the remaining predictions and annotations of the same field type on the same page. It uses a 0.50 intersection-over-union threshold on DocILE's pseudo-character centers. Confidence bands count strict row-free matches and false positives by the prediction's exported score.

| Field | Our strict row-free F1 | Organizer strict row-free F1 | Extra matches from our model at 0.50 |
| --- | ---: | ---: | ---: |
| Description | 11.82% | 61.88% | 397 |
| Quantity | 30.78% | 78.01% | 7 |
| Gross unit price | 35.87% | 80.88% | 16 |
| Gross amount | 44.14% | 76.94% | 32 |

Description boxes accounted for 397 of the 452 extra matches. Quantities had 3,817 strict row-free false positives and only seven additional matches after relaxing localization. These results give two priorities for development. Inspect description span boundaries and investigate which fields or page regions produce surplus quantity predictions. Use the separate tuning set for choosing confidence cutoffs.

### Confidence cutoff on the tuning set

The existing cutoff sweep reused the same checkpoint's saved predictions on 527 frozen tuning invoices, of which 490 had eligible line-item annotations. The best LIR cutoff among the five tested values was **0.60**. F1 rose from **26.27% to 28.70%** as false positives fell from 10,391 to 7,117 and recall fell from 41.32% to 36.63%. This is a tuning result for the four line-item fields and uses the row-aware scorer.

The report is at `.local-runs/model04/model04-bfd867e21a034bd1b2c8bc2b5088bc40/cutoff-sweep.json`.

## Reproduce the final organizer checkpoint

The final checkpoint is `layoutlmv3_ours_with_synthetic_pretraining_315750` in the downloaded synthetic ZIP. The reproduction runner uses the organizers' inference code, all of its LIR field types, the cached Microsoft processor, and the DocILE OCR and page images. It evaluates new inference and the released predictions on the same documents.

The five-invoice smoke run reproduced **50.85% LIR F1** for both sets of predictions, with 75 true positives, 68 false positives, and 77 false negatives each. All five documents matched on field types, boxes, and row membership. AP differed by 0.013 percentage points. The smoke report is at `.local-runs/docile-organizer-reproduction/smoke-20261215-070223-630/comparison.json`.

Use the existing upstream checkout at commit `45f1f00d184664e23b0fb657574ce07b2bfac065`. The full run is intended for manual execution and compares all 500 validation invoices. Omit `--full` for a five-invoice rerun. The runner uses the copy of Poppler under `.local-runs/docile-organizer-reproduction/poppler/Library/bin` when present. You may also pass `--poppler-dir` explicitly or use Poppler from PATH.

```powershell
$run = '.local-runs/docile-organizer-reproduction'
$output = "$run/full-" + (Get-Date -Format 'yyyyMMdd-HHmmss-fff')
$previousPythonPath = $env:PYTHONPATH
try {
  $env:PYTHONPATH = (Resolve-Path '.venv-data05/Lib/site-packages').Path
  .\.venv-data02\Scripts\python.exe -B -u -m tools.docile_organizer_reproduction `
    --upstream "$run/upstream" --output $output --full
  if ($LASTEXITCODE -ne 0) { throw 'Organizer checkpoint reproduction failed.' }
} finally {
  $env:PYTHONPATH = $previousPythonPath
}
```

All 527 invoices in the project's existing tuning split and all 2,985 invoices in its fitting split belong to the official DocILE training split. The existing tuning split therefore cannot establish unseen-layout performance for the organizer checkpoint. Use official validation for reproduction and development, then freeze the experiment before the official test comparison.

### Full validation reproduction

| LIR metric across 500 validation invoices | Local inference | Released predictions |
| --- | ---: | ---: |
| F1 | 68.1064% | 68.1130% |
| Precision | 70.4306% | 70.4447% |
| Recall | 65.9307% | 65.9307% |
| True positives | 7,017 | 7,017 |
| False positives | 2,946 | 2,944 |
| False negatives | 3,626 | 3,626 |

Fields, boxes, and row membership matched on 496 of 500 invoices. The F1 difference was 0.0066 percentage points. The paired report is at `.local-runs/docile-organizer-reproduction/full-20261215-070724-669/comparison.json`.

### Fine-tune the description labels

This pilot continues from the verified final checkpoint. It updates the two output rows for the beginning and continuation of a line-item description, using annotated description boxes and the organizer's snapped OCR and reading order. Training uses the project's fitting invoices from the official training split. It skips pages where the current model gets every description tag right. The backbone, shared classifier layers, and other label output rows are frozen.

The saved 24-update candidate removed one description false positive on the five-invoice smoke sample. All-field LIR F1 rose from 50.85% to 51.02%, while description F1 rose from 28.57% to 29.09%. The smoke sample verifies the checkpoint and scoring path. Use the full validation set to measure the candidate's effect.

Run the saved candidate against the frozen local organizer run on all 500 validation invoices. The comparison reports both all-field LIR F1 and description F1.

```powershell
$run = '.local-runs/docile-organizer-reproduction'
$baseline = "$run/full-20261215-070724-669"
$candidate = "$run/description-pilot-20261215-072916-069"
$output = "$candidate/validation-full-" + (Get-Date -Format 'yyyyMMdd-HHmmss-fff')
$previousPythonPath = $env:PYTHONPATH
try {
  $env:PYTHONPATH = (Resolve-Path '.venv-data05/Lib/site-packages').Path
  .\.venv-data02\Scripts\python.exe -B -u -m tools.docile_organizer_reproduction `
    --upstream "$run/upstream" --baseline-run $baseline --checkpoint "$candidate/checkpoint" `
    --output $output --full
  if ($LASTEXITCODE -ne 0) { throw 'Candidate validation failed.' }
} finally {
  $env:PYTHONPATH = $previousPythonPath
}
```

To reproduce training, run `tools.docile_organizer_finetune` in the same Python environment with `--upstream "$run/upstream" --baseline-run $baseline --steps 24` and a new `--output` directory.

On all 500 validation invoices, overall LIR F1 moved from **68.1064% to 68.1097%** and description F1 moved from **60.8764% to 60.8923%**. The candidate removed one false description prediction. Description recall stayed at 63.56%, with 669 missed descriptions in both runs. Fields, boxes, and row membership matched on 498 invoices. The comparison is at `.local-runs/docile-organizer-reproduction/description-pilot-20261215-072916-069/validation-full-20261215-073338-358/comparison.json`.

### Trace the missed descriptions

The description diagnostic uses the saved predictions, the original OCR, and standard DocILE row matching over all line-item labels. The OCR check counts normalized annotation words also present inside the annotated box, allowing repeats and ignoring order. High word recall means at least 80% of those words were recovered. Box overlap uses DocILE's OCR-based pseudo-character centers.

| Among 496 missed descriptions with high OCR word recall | Count |
| --- | ---: |
| A description prediction overlaps the annotation but needs a box or span change | 292 |
| No description prediction shares an OCR character center with the annotation | 186 |
| Exact field match becomes possible when the row constraint is dropped | 18 |

The row had another correctly matched field for 126 of the 186 misses without a description overlap. These counts point to both missing description predictions and span boundary problems. The OCR word check measures text availability and does not verify reading order. The diagnosis alone cannot distinguish token classification errors from candidates lost during grouping or merging.

```powershell
$run = '.local-runs/docile-organizer-reproduction/description-pilot-20261215-072916-069/validation-full-20261215-073338-358'
& './.venv-data05/Scripts/python.exe' -B -m tools.docile_description_diagnostics `
  --run $run --output "$run/description-diagnostics-recheck.json"
```

The saved report is at `$run/description-diagnostics-with-rows.json` and includes a few examples per box category.

### Trace raw tags and row assignments

The trace observes the candidate's raw description probabilities before word-label selection and uses the organizer's intermediate output to identify the selected labels and row IDs before merging. It reproduced the saved field boxes and groupings on all 10 traced invoices. The 15 descriptions were selected as examples of five error patterns on inspected validation, so their counts describe the sample.

| Pattern | Cases | Earliest observed difference |
| --- | ---: | --- |
| No final description overlaps | 3 | Two had no raw description tags above 0.5. One had a raw tag that lost word-label selection. |
| Short description | 3 | Some annotated OCR words lacked raw description tags in every case. |
| Fragmented description | 3 | All annotated words were selected, but the words were split across two predicted line items before merging. |
| Description includes extra text | 3 | All annotated words were selected. Each final box also enclosed two or three pre-merge description words outside the annotation. |
| Exact match without row assignment | 3 | The full text was selected. Two had no original row ID and the third still missed under row-aware scoring. |

Run the trace in the model environment with the saved diagnostic that includes annotation boxes.

```powershell
$run = '.local-runs/docile-organizer-reproduction'
$candidate = "$run/description-pilot-20261215-072916-069"
$val = "$candidate/validation-full-20261215-073338-358"
$previousPythonPath = $env:PYTHONPATH
try {
  $env:PYTHONPATH = (Resolve-Path '.venv-data05/Lib/site-packages').Path
  & './.venv-data02/Scripts/python.exe' -B -m tools.docile_description_tag_trace `
    --upstream "$run/upstream" --checkpoint "$candidate/checkpoint" `
    --diagnostics "$val/description-diagnostics-with-boxes.json" `
    --output "$candidate/tag-trace-recheck"
} finally {
  $env:PYTHONPATH = $previousPythonPath
}
```

The saved report is at `$candidate/tag-trace-20261215-080752-399/description-tag-trace.json`.

### Test the last encoder block

This candidate starts from the same frozen organizer checkpoint as the description-only pilot. It replays the same 24 pages in the same order, with a learning rate of `3e-5` for the two description output rows and `1e-5` for the final encoder block. The original inference and merging rules are used for both models.

```powershell
$run = '.local-runs/docile-organizer-reproduction'
$baseline = "$run/full-20261215-070724-669"
$control = "$run/description-pilot-20261215-072916-069"
$candidate = "$run/description-last-block-" + (Get-Date -Format 'yyyyMMdd-HHmmss-fff')
$previousPythonPath = $env:PYTHONPATH
try {
  $env:PYTHONPATH = (Resolve-Path '.venv-data05/Lib/site-packages').Path
  & './.venv-data02/Scripts/python.exe' -B -u -m tools.docile_organizer_finetune `
    --upstream "$run/upstream" --baseline-run $baseline `
    --replay-updates "$control/training.json" --train-last-block --steps 24 --output $candidate
  if ($LASTEXITCODE -ne 0) { throw 'Last-block fine-tuning failed.' }
  & './.venv-data02/Scripts/python.exe' -B -u -m tools.docile_organizer_reproduction `
    --upstream "$run/upstream" --baseline-run $baseline --checkpoint "$candidate/checkpoint" `
    --output "$candidate/validation-full" --full
  if ($LASTEXITCODE -ne 0) { throw 'Last-block validation failed.' }
} finally {
  $env:PYTHONPATH = $previousPythonPath
}
```

Compare `$candidate/validation-full/comparison.json` with the description-only pilot's full validation report. Check description F1 and recall alongside all-field LIR F1. The last block is shared by all labels, so their predictions can change even when their output weights stay frozen.

On the 500 validation invoices, the matched 24-page run produced these results.

| Checkpoint | Overall LIR F1 | Description F1 | Description recall |
| --- | ---: | ---: | ---: |
| Frozen organizer | 68.1064% | 60.8764% | 63.5621% |
| Description-only pilot | 68.1097% | 60.8923% | 63.5621% |
| Description rows and last encoder block | 68.1227% | 60.6425% | 63.2353% |

The last-block run recovered one additional field overall and lost six description matches against the description-only pilot. It did not meet the description improvement criterion. Boxes and row membership matched the frozen organizer on 436 of 500 invoices. This result measures one update budget and learning-rate pair. The report is at `.local-runs/docile-organizer-reproduction/description-last-block-20261215-081558-667/validation-full/comparison.json`.

### Test same-line row repair with frozen model predictions

The repair uses saved predictions from the original organizer checkpoint. It joins two adjacent predicted rows when they contain nearby description fragments on the same visual line, all fields in each row align to that line, and the rows have no overlapping non-description field types. It leaves chains with multiple possible neighbors intact. The aligned fragments are combined into a single description box. Other fields retain their source boxes, values, and scores.

| Metric on 500 inspected validation invoices | Frozen predictions | With row repair |
| --- | ---: | ---: |
| Overall LIR F1 | 68.1064% | 68.1584% |
| Description F1 | 60.8764% | 61.0966% |
| Description true positives | 1,167 | 1,170 |
| All-field true positives | 7,017 | 7,021 |

Four pairs of rows were joined across three invoices. Every previously matched field stayed matched on the changed invoices. The rule was designed after inspecting validation traces, so this is a development result.

```powershell
$run = '.local-runs/docile-organizer-reproduction'
$output = "$run/row-grouping-" + (Get-Date -Format 'yyyyMMdd-HHmmss-fff')
& './.venv-data05/Scripts/python.exe' -B -m tools.docile_row_grouping_trial `
  --run "$run/full-20261215-070724-669" --output $output
```

The saved report is at `$run/row-grouping-20261215-083608-656/comparison.json`.

### Compare standard and targeted full-label fine-tuning

Both arms start from the final organizer checkpoint and train the full 116-label head and last encoder block for 300 updates. They use the upstream annotation-to-token rules for header fields, line-item fields, and row boundaries. All earlier encoder blocks stay frozen. Both arms use the same objective, learning rate, and original inference rules.

The planner scores 600 pages from distinct fitting invoices. It estimates difficulty from missed description tokens and row-boundary tag errors inside annotated descriptions using the frozen checkpoint. The standard arm uses the first 300 pages in seeded fitting order. The targeted arm keeps the first 150 pages and replaces the other 150 with the highest-error pages from the reserve pool. Planning uses only fitting annotations. The planned updates and mean error scores are printed before training.

The one-update smoke test restored the 116-label head, saved a checkpoint after training, and successfully scored five validation invoices. Its report is at `.local-runs/docile-organizer-reproduction/full-label-smoke-20261215-084005-418/validation-smoke/comparison.json`. The smoke test verifies the workflow.

Run the longer experiment manually from the repo root.

```powershell
$run = '.local-runs/docile-organizer-reproduction'
$study = "$run/full-label-study-" + (Get-Date -Format 'yyyyMMdd-HHmmss-fff')
$plan = "$study/plan.json"
$common = @('--upstream', "$run/upstream", '--baseline-run', "$run/full-20261215-070724-669")
$python = './.venv-data02/Scripts/python.exe'
$previousPythonPath = $env:PYTHONPATH
try {
  $env:PYTHONPATH = (Resolve-Path '.venv-data05/Lib/site-packages').Path
  & $python -B -u -m tools.docile_full_label_trial @common plan `
    --steps 300 --pool-pages 600 --output $plan
  if ($LASTEXITCODE -ne 0) { throw 'Fitting-page planning failed.' }
  foreach ($arm in @('standard', 'targeted')) {
    $candidate = "$study/$arm"
    & $python -B -u -m tools.docile_full_label_trial @common train `
      --plan $plan --arm $arm --output $candidate
    if ($LASTEXITCODE -ne 0) { throw "Training failed for $arm." }
    & $python -B -u -m tools.docile_organizer_reproduction @common `
      --checkpoint "$candidate/checkpoint" --output "$candidate/validation-full" --full --row-diagnostics
    if ($LASTEXITCODE -ne 0) { throw "Validation failed for $arm." }
  }
} finally {
  $env:PYTHONPATH = $previousPythonPath
}
```

Compare `$study/standard/validation-full/comparison.json` and `$study/targeted/validation-full/comparison.json`. Look at overall LIR F1, description recall and F1, and the change in exact field matches when the scorer drops the row constraint. The frozen organizer is scored in both reports.

#### Results on the 500 validation invoices

| Checkpoint | Overall LIR F1 | Description F1 | Description recall | Exact field matches lost when rows are required |
| --- | ---: | ---: | ---: | ---: |
| Frozen organizer | 68.1064% | 60.8764% | 63.5621% | 228 |
| Standard, 300 updates | 68.0281% | 60.5462% | 63.3987% | 231 |
| Targeted, 300 updates | 67.9273% | 60.0521% | 62.7996% | 235 |

Both runs used the planned 300 pages, shared 150, and started from the same frozen checkpoint. The frozen model had a nonzero description or row-boundary error score on just one page in the standard arm and two pages in the targeted arm. The targeted sampling therefore produced little separation on the selected error signal. These results compare the two sampled arms under this protocol. They leave open whether a pool with substantially more genuine description and row failures would help.

The plan and both reports are under `.local-runs/docile-organizer-reproduction/full-label-study-20261215-084320-410`.

#### Audit the fitting-page selection score

The frozen checkpoint was run with the original inference rules on eight seeded samples from the pages scored zero by the planner and on both pages scored positive. The audit scored each sampled page after word selection and row grouping.

| Original selection score | Pages | Pages with a final description error | Missed descriptions | False description predictions |
| --- | ---: | ---: | ---: | ---: |
| Zero | 8 | 1 | 3 | 9 |
| Positive | 2 | 1 | 1 | 1 |

The three misses and nine false predictions in the zero-score group came from one page. Two of those misses had high OCR word recall. Removing the row constraint did not produce an exact match for any of the four missed descriptions. A zero selection score therefore does not guarantee a correct final description. This small sample does not establish how often that happens across all 600 pages.

For a larger audit, increase `--zero-pages` while keeping the same fitting plan. The following command uses 60 zero-score pages and both positive-score pages. It runs inference only and does not train a model.

```powershell
$run = '.local-runs/docile-organizer-reproduction'
$output = "$run/fitting-pool-audit-" + (Get-Date -Format 'yyyyMMdd-HHmmss-fff')
$previousPythonPath = $env:PYTHONPATH
try {
  $env:PYTHONPATH = (Resolve-Path '.venv-data05/Lib/site-packages').Path
  & './.venv-data02/Scripts/python.exe' -B -u -m tools.docile_fitting_pool_audit `
    --upstream "$run/upstream" --baseline-run "$run/full-20261215-070724-669" `
    --plan "$run/full-label-study-20261215-084320-410/plan.json" `
    --zero-pages 60 --positive-pages 2 --output $output
  if ($LASTEXITCODE -ne 0) { throw 'Fitting-pool audit failed.' }
} finally {
  $env:PYTHONPATH = $previousPythonPath
}
```

The ten-page audit is at `$run/fitting-pool-audit-20261215-100810-806/fitting-pool-audit.json`.

The 62-page follow-up found final description errors on **11 of the 60 zero-score pages**. Each of those 11 pages had at least one false positive and one false negative. In total they had 33 missed descriptions and 35 false predictions. The three pages with the most errors accounted for 39 of the 68 errors. Nine pages had at least one missed description with high OCR word recall, for 23 such misses in total. The two positive-score pages repeated the earlier audit results, and dropping the row constraint recovered none of the 34 misses across the sample. These data support using final description errors to identify fitting cases that the raw tag score missed.

The expanded audit is at `$run/fitting-pool-audit-20261215-101015-220/fitting-pool-audit.json`.

#### Rank the audited reserve pages

The ranking measures final description errors as `(missed + false predictions) / (matched + missed + false predictions)`. Ties favor misses with high OCR word recall, followed by more total errors. Only reserve invoices with an observed final description error count as confirmed replacements. The ranking also reports audit coverage for the pages retained in the standard arm and the pages that would be replaced.

Combining the 62-page audit and a four-page reserve smoke batch confirmed **8 eligible invoices among 30 audited reserve invoices**. There are 270 unaudited reserve invoices and 150 replacements in the proposed matched design. The ranking does not count unaudited invoices as eligible. The saved ranking is at `$run/fitting-pool-reserve-smoke-20261215-101755-445/ranking.json`.

The following block audits up to 60 additional zero-score reserve pages, skips all completed reserve audit batches and the original expanded audit, and refreshes the ranking. It runs inference on the new batch and does not train a model.

```powershell
$run = '.local-runs/docile-organizer-reproduction'
$plan = "$run/full-label-study-20261215-084320-410/plan.json"
$baseline = "$run/full-20261215-070724-669"
$batch = "$run/fitting-pool-reserve-" + (Get-Date -Format 'yyyyMMdd-HHmmss-fff')
$previousAudits = @("$run/fitting-pool-audit-20261215-101015-220/fitting-pool-audit.json")
$previousAudits += @(Get-ChildItem $run -Directory -Filter 'fitting-pool-reserve-*' | ForEach-Object {
    $path = Join-Path $_.FullName 'fitting-pool-audit.json'
    if (Test-Path -LiteralPath $path) { $path }
})
$excludeArgs = @($previousAudits | ForEach-Object { '--exclude-audit'; $_ })
$previousPythonPath = $env:PYTHONPATH
try {
  $env:PYTHONPATH = (Resolve-Path '.venv-data05/Lib/site-packages').Path
  & './.venv-data02/Scripts/python.exe' -B -u -m tools.docile_fitting_pool_audit `
    --upstream "$run/upstream" --baseline-run $baseline --plan $plan --partition reserve `
    --zero-pages 60 --positive-pages 2 --output $batch @excludeArgs
  if ($LASTEXITCODE -ne 0) { throw 'Reserve batch audit failed.' }
} finally {
  $env:PYTHONPATH = $previousPythonPath
}
$allAudits = $previousAudits + @("$batch/fitting-pool-audit.json")
$auditArgs = @($allAudits | ForEach-Object { '--audit'; $_ })
& './.venv-data05/Scripts/python.exe' -B -m tools.docile_fitting_pool_rank `
  --plan $plan --output "$batch/ranking.json" @auditArgs
```

The first 60-page reserve batch added 13 error-bearing pages, bringing the reserve to 21 confirmed replacements among 90 audited invoices. The 90 invoices had 82 missed descriptions and 141 false description predictions. Three invoices accounted for 140 of these 223 errors. With 210 reserve invoices unaudited, the proposed 150-replacement design would require 129 more error-bearing pages. The updated ranking is at `$run/fitting-pool-reserve-20261215-101945-320/ranking.json`.

#### Run the 20 audited replacements

The saved plan selects the 20 highest-ranked audited reserve invoices. It replaces 20 audited standard pages with no final description errors, pairing them to minimize the absolute difference in annotated description count. The other 280 updates stay at the same positions. Ten pairs matched exactly on description count. The replaced standard pages have 179 annotated descriptions and the reserve pages have 222, so description density remains a source of variation.

The replacements have 81 missed descriptions and 139 false description predictions under the frozen model's final inference. All 20 scored zero under the original raw description and boundary selection metric. The one-update smoke test produced a valid checkpoint and reproduced the frozen output on all five smoke invoices. The full-label token objective and inference rules are the same as in the completed standard run. This experiment tests whether changing which fitting pages are replayed can help. It does not directly optimize the final description errors.

Run only the targeted arm. The previously completed standard arm has the original sequence and is the matched reference.

```powershell
$run = '.local-runs/docile-organizer-reproduction'
$study = "$run/audited-replacements-20261215-102443-587"
$common = @('--upstream', "$run/upstream", '--baseline-run', "$run/full-20261215-070724-669")
$python = './.venv-data02/Scripts/python.exe'
$previousPythonPath = $env:PYTHONPATH
try {
  $env:PYTHONPATH = (Resolve-Path '.venv-data05/Lib/site-packages').Path
  & $python -B -u -m tools.docile_full_label_trial @common train `
    --plan "$study/plan.json" --arm targeted --output "$study/targeted"
  if ($LASTEXITCODE -ne 0) { throw 'Audited replacement training failed.' }
  & $python -B -u -m tools.docile_organizer_reproduction @common `
    --checkpoint "$study/targeted/checkpoint" --output "$study/targeted/validation-full" `
    --full --row-diagnostics
  if ($LASTEXITCODE -ne 0) { throw 'Audited replacement validation failed.' }
} finally {
  $env:PYTHONPATH = $previousPythonPath
}
```

Compare `$study/targeted/validation-full/comparison.json` with the completed standard run at `$run/full-label-study-20261215-084320-410/standard/validation-full/comparison.json`.

The completed targeted run used all 300 planned updates and shared exactly 280 update positions with the standard run. Both used the same frozen checkpoint, device, learning rate, and weight decay.

| Checkpoint | Overall LIR F1 | Description F1 | Description recall | False description predictions | Exact description matches lost when rows are required |
| --- | ---: | ---: | ---: | ---: | ---: |
| Frozen organizer | 68.1064% | 60.8764% | 63.5621% | 831 | 19 |
| Standard | 68.0281% | 60.5462% | 63.3987% | 845 | 22 |
| Audited replacements | 68.0783% | 60.9903% | 63.3987% | 817 | 22 |

Relative to the standard run, the audited replacements removed 28 false description predictions, while the description match count remained at 1,164. The median recorded token loss on the 20 replacement updates was about 0.00000064. The trial changed the selected pages while retaining the existing token objective, and its description gains came from precision. The overall F1 remained below the frozen organizer. The report is at `$study/targeted/validation-full/comparison.json`.

#### Trace the errors on all 20 fitting replacements

The frozen organizer reproduced the saved fitting predictions on all 20 invoices. The selected pages contained 81 missed descriptions and 139 false description predictions. For 72 of the misses, OCR recovered at least 80% of the annotated words. All OCR words used in those 72 traces had already been selected as descriptions before merging. No traced description word lost to a competing label.

Of the 72 high-OCR misses, 46 had multiple final fragments. In 41 of those 46 cases, all description words belonged to one numbered predicted row before merging. Selecting the overlapping fragments from that row with the gold box and joining their boxes produced an exact pseudo-character-center match in all 41 cases. This diagnostic uses annotation boxes to choose fragments. It establishes possible localization recovery on the fitting sample, while an inference-time rule must identify the correct fragments using the predictions alone.

The trace is at `$study/error-trace-20261215-135931-988/audited-error-trace.json`. These fitting cases support testing within-row description merging before spending time on a word-label competition loss.

#### Test merging descriptions within an existing row

The rule uses the frozen organizer's saved predictions and the cached OCR. It joins description fragments that share a numbered row, page, and visual line when an aligned non-description field is present. The maximum horizontal gap is four times the taller fragment's normalized height. The merged box must cover exactly the OCR character centers already covered by its fragments. The fitting check recovered the exact description location in all 41 previously traced same-row fragment cases without using annotations to select merges.

| Metric on 500 inspected validation invoices | Frozen organizer | With within-row merge |
| --- | ---: | ---: |
| Overall LIR F1 | 68.1064% | 68.2209% |
| Description F1 | 60.8764% | 61.4619% |
| Description precision | 58.4084% | 59.2125% |
| Description recall | 63.5621% | 63.8889% |

The rule joined 17 fragment groups across eight invoices. It recovered eight exact descriptions and lost two previously correct matches, for a net gain of six. Non-description predictions and row IDs were preserved. This is a validation result for post-processing with the model frozen.

```powershell
$run = '.local-runs/docile-organizer-reproduction'
$output = "$run/within-row-description-merge-" + (Get-Date -Format 'yyyyMMdd-HHmmss-fff')
& './.venv-data05/Scripts/python.exe' -B -m tools.docile_within_row_merge_trial `
  --run "$run/full-20261215-070724-669" --output $output
```

The saved report is at `$run/within-row-description-merge-20261215-140411-921/comparison.json`.

Of the 17 joins, eight recovered a description, two lost a previously correct description, and seven did neither. In both losses, one fragment already matched the entire annotated description. The other fragment contained OCR characters annotated as a unit of measure in one invoice and as quantity in the other. Both extra fragments scored above 0.99 as descriptions. The failed joins spanned 3.42 and 1.91 normalized text heights. Five successful joins spanned 3.04 to 3.18 heights, so a gap limit tight enough to reject both losses would also reject those five recoveries.

The OCR check blocks joins that enclose new characters between fragments. It accepts characters already present in either fragment, even when the model assigned them the wrong field type. The review is at `$run/within-row-description-merge-20261215-140411-921/join-review.json`. The two examples point to testing column evidence on fitting invoices before revising the rule.

#### Check for neighboring quantity and unit columns

The optional column check rejects a proposed join when one fragment aligns with a quantity or unit-of-measure prediction in an adjacent numbered row on the same page. It also rejects a repeated standalone unit word at an aligned position when both rows have aligned quantity predictions. The rule uses predicted fields, boxes, and text.

On the 20 audited fitting invoices the check retained all 64 proposed joins, including the 41 traced fragment locations. Since it blocked no joins there, this verifies preservation on that sample. The two validation failures informed the column assumptions.

| Metric on 500 inspected validation invoices | Frozen organizer | Merge alone | Merge with column check |
| --- | ---: | ---: | ---: |
| Overall LIR F1 | 68.1064% | 68.2209% | 68.2337% |
| Description F1 | 60.8764% | 61.4619% | 61.5344% |
| Previously missed descriptions recovered | 0 | 8 | 8 |
| Previously correct descriptions lost | 0 | 2 | 0 |

The check blocked precisely the two investigated joins. All other joins and non-description predictions stayed the same. The scores are development results from the same validation set used to identify the failures.

```powershell
$run = '.local-runs/docile-organizer-reproduction'
$output = "$run/within-row-column-check-" + (Get-Date -Format 'yyyyMMdd-HHmmss-fff')
& './.venv-data05/Scripts/python.exe' -B -m tools.docile_within_row_merge_trial `
  --run "$run/full-20261215-070724-669" --output $output --column-check
```

The saved report is at `$run/within-row-column-check-20261215-140901-268/comparison.json`.

### Export the frozen pair for the official test

The export uses the final organizer checkpoint for one inference pass and applies the frozen column-checked merge to a copy of its predictions. The lock records the checkpoint, test archive, code, processor, and rendering fingerprints. Both exports retain all supported line-item labels and omit text for localization scoring. [DocILE prediction format](https://github.com/rossumai/docile#predictions-format-and-running-evaluation)

The five-invoice smoke run generated two valid files with the same 200 fields. None of the five invoices triggered a join. The submission formatter also reproduced the expected repaired outputs on six validation invoices with known joins. The smoke files are for verification.

Run the full 1,000-invoice export manually from the repo root.

```powershell
$run = '.local-runs/docile-organizer-reproduction'
$study = "$run/official-column-merge-20261215-141311-031"
$output = "$study/full"
$previousPythonPath = $env:PYTHONPATH
try {
  $env:PYTHONPATH = (Resolve-Path '.venv-data05/Lib/site-packages').Path
  & './.venv-data02/Scripts/python.exe' -B -u -m tools.docile_organizer_test_pair `
    --upstream "$run/upstream" --baseline-run "$run/full-20261215-070724-669" `
    --development-report "$run/within-row-column-check-20261215-140901-268/comparison.json" `
    export --lock "$study/lock.json" --output $output
  if ($LASTEXITCODE -ne 0) { throw 'Paired test export failed.' }
} finally {
  $env:PYTHONPATH = $previousPythonPath
}
```

After `Paired test exports:`, check `$output/summary.json` for 1,000 documents and the merge counts. The two Task 2 files are `organizer-frozen-lir.json` and `organizer-column-merge-lir.json`. Submit them as separate methods to measure full-test and zero-shot layout F1. [DocILE Task 2 portal](https://rrc.cvc.uab.es/?ch=26&com=mymethods&task=2)
