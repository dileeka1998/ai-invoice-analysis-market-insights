# APP-06 live extraction comparison

Use **Uploads** to choose a method for review. With a standalone checkpoint, **Compare all three methods** displays OCR + rules, the fine-tuned LayoutLMv3 and the frozen ensemble side by side. Selecting **LayoutLMv3 + RoBERTa · Enhanced** changes the checkbox to **Compare all four methods** and adds the recovered result alongside those three. Each upload creates one review. To review another method, submit a separate job.

## Start a local demo

Use Docker Desktop with the [existing local setup](APPLICATION_FOUNDATION.md) and run these commands from the repository root. The optional demo uses its own Compose project, port and MySQL volume. Demo users and passwords are in the setup guide. The commands assume the local research assets from the [organizer reproduction](DOCILE_SYNTHETIC_PRETRAINING.md) and [paired ensemble](DOCILE_ENSEMBLE_TEST_PAIR.md). Keep those private. A fresh Git checkout does not contain weights.

```powershell
python -B -m tools.prepare_app_ensemble
```

This offline step checks the organizer code and weights and creates an ignored folder under `.local-models/docile_app_v1`. It copies roughly 1 GB. If your releases are elsewhere, pass `--ner` for the organizer `baselines/NER` directory, `--layout` for the extracted 315750 directory and `--roberta` for the 316500 directory with tokenizer. Use the pinned source revision in the preparation script. It adapts the two document loops without the organizer CLI, dataset loading or scoring. The worker rechecks the resulting file hashes. Keep the LayoutLMv3 processor under `.local-models/cfbbbff0762e6aab37086fdd4739ad14fe7d5db4`. If overriding the model cache, make both directories available in the mounted cache.

In a dedicated PowerShell window set the following overrides. The checkpoint below is this workstation's historical 600-update run. On another machine use your own relative path inside the mounted checkpoint directory. A cold Docker build can take longer than five minutes.

```powershell
$env:EXTRACTION_PIPELINE = 'ensemble'
$env:LAYOUTLMV3_CHECKPOINT = 'model02-263086163da946a0bf039411ef70f6ca/invoice-model.safetensors'
$env:WEB_PORT = '18086'
docker compose -p invoice-phase1-check up --build -d --wait
docker compose -p invoice-phase1-check logs --tail 20 extraction
```

Wait for the worker to report `Extraction pipeline: ensemble`. The API and web server can be ready before model loading finishes. Open [the demo](http://127.0.0.1:18086) and sign in as Alice. The demo uses separate records from the normal app. To stop it while preserving its test database, run `docker compose -p invoice-phase1-check stop` in the same window. Close the window to discard these environment overrides.

| Worker mode | Selection available for new uploads |
| --- | --- |
| `ocr-rules` (default) | OCR + rules |
| `layoutlmv3` with a checkpoint | OCR + rules or the local fine-tuned LayoutLMv3 |
| `ensemble` without a standalone checkpoint | OCR + rules, original ensemble or Enhanced |
| `ensemble` with a standalone checkpoint | All four choices and optional comparison |

Recreate the API and worker together after a configuration change. The API runs an additive migration on startup. Older records remain readable. A legacy queued job with no recorded method uses the worker default. A job that explicitly requests a missing pipeline fails without substitution.

## Demonstrate the workflow

1. Upload a fictional PDF, PNG or JPEG. Choose **LayoutLMv3 + RoBERTa**, enable comparison and submit.
2. Open a completed filename and choose **Compare methods**. Switch between **Line items** and **Invoice fields**. Use **Show sources and scores** for source pages and available model scores. **Processing** shows time and memory for the selected method. Row counts indicate coverage. They cannot tell you which rows are correct.
3. Open **Review invoice**. Check the highlighted source for a description or quantity. Correct a value, save it, verify the invoice and open it again.
4. Confirm the comparison still contains the original predictions. Only the selected record receives review revisions. The same extraction can also be run alone with comparison disabled.
5. Use Bob's test account to confirm Alice's uploads are absent. No model or external API key is needed for layout generation during this walkthrough.

## Phase 1.1 — Enhanced table recovery

Keep `EXTRACTION_PIPELINE=ensemble`. Enhanced is a per-upload choice (`X-Extraction-Pipeline: ensemble-plus`) on that worker. It uses the same frozen models and weights. Existing uploads keep their original extraction and edits. Re-upload the same file with Enhanced selected to compare it with a previous result.

1. Check the selected method and the recovery note in **Extracted invoice**. Use comparison to inspect the frozen ensemble next to Enhanced.
2. Open **Review invoice**. Select a recovered description, quantity and row total. Check the highlighted boxes against the printed row. A correct multiplication can still accompany an OCR spelling error.
3. Check the printed invoice total, tax, discounts and any missing rows before verification. Confirm date and currency separately. This step never infers currency, dates or missing amounts from arithmetic.

### When recovery runs

The retry targets incomplete single-page invoices. The worker tries a second Tesseract segmentation mode to locate one table with a reference column, description, quantity, unit price and line total. It requires at least three consecutive printed row IDs with regular spacing. It skips multi-page uploads, tables with ambiguous boundaries and records where every detected row already has all four core fields. A complete-looking extraction can still have missed a row.

The worker assigns words by column and printed row position. It rereads description and quantity columns, joins wrapped lines and reuses the original OCR for prices and amounts. A single LayoutLMv3 numeric prediction scoring at least 0.99 can supply a cell if its box fits inside that row and column. A disagreement with a readable numeric cell, an incomplete row or a quantity × price discrepancy greater than 0.01 keeps the original ensemble rows. Recovery uses a separate time budget of up to 20 seconds within the existing job deadline.

Accepted rows have source boxes and a **Recovered table row** label. A different existing grand total triggers a warning and stays unchanged. If the total is missing, the worker tries contrast normalization and requires a unique printed **Total** beneath the table matching the row sum. A missing or ambiguous footer stays empty. A successful table check does not establish transcription accuracy.

### Interpreting comparisons

The original ensemble runs once. Its raw predictions remain in `extraction_predictions.result`. The Enhanced review record carries `pipeline=ensemble-plus` and a `tableRecovery` status. With comparison enabled, the original ensemble snapshot is available alongside the Enhanced snapshot. Their times overlap because Enhanced includes that same inference plus recovery. Do not add the two times together.

The original application failure involved missing one-digit quantities, descriptions split across rows and amounts classified as codes. On a read-only replay of that one four-row upload, Enhanced recovered the four quantities, four prices, four line totals and a matching printed grand total. All four descriptions had text, with some character recognition errors. This is a development check on a known failure. Evaluate on additional independently labelled layouts before reporting a general accuracy gain. The DocILE scoring scripts and frozen research thresholds are unchanged.

## How the pipeline works

All methods start with the same English Tesseract words and normalized coordinates. The historical LayoutLMv3 and the ensemble's organizer LayoutLMv3 have distinct weights. The ensemble uses the original OCR header rules and app header recovery. For line items it runs frozen RoBERTa and LayoutLMv3 on each nonempty page, including their overflow windows. The worker treats Tesseract rectangles as the word boundaries. Row IDs are unique across pages. Cross-page row stitching is outside this adapter.

After the guarded description and schedule repairs, RoBERTa candidates survive at a score of at least 0.99 or with matching field type and nonempty OCR character centers in the secondary predictions. SPOTS unit splitting and price-guarded date splitting follow. Words, scores, page positions and row membership are preserved for review. App-specific recovery can change the displayed values. The original method payload and comparison alternatives stay in the database.

The [72.16% full test and 65.73% zero-shot figures](demo/supervisor-demo-2/EVIDENCE.md) describe DocILE line-item recognition using cached benchmark OCR. The upload pipeline uses a different OCR source and has no hidden labels. It does not compute live F1. Model scores are uncalibrated. Score matched, independently labelled inputs before drawing conclusions about upload accuracy.

## Storage and measurements

The authenticated `GET /api/upload-jobs/pipelines` endpoint supplies the available methods. The upload request accepts `X-Extraction-Pipeline` and `X-Compare-Methods` headers. A retry key is tied to the file and method settings. Comparison uses one shared OCR pass and executes the three extractors sequentially under the existing 180-second job deadline. Failure of a requested method prevents partial results entering review.

The API exposes the original per-method snapshots to the owner via the existing extraction endpoint. Only the selected record feeds review and verification. The worker samples its own resident memory every 50 ms and at stage boundaries. This includes other resident weights and excludes child processes such as Tesseract. Shared OCR is timed separately. Per-method figures include recovery and exclude startup, queueing and database writes. Treat these as diagnostics. A controlled resource comparison needs separate processes, matched workloads and repeated runs.
