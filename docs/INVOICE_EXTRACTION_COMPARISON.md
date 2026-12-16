# APP-04 invoice extraction comparison

[Local application benchmark results](results/local/application.md) · [Results index](results/README.md)

The benchmark compares the current Tesseract worker with a CPU [PP-StructureV3](https://www.paddleocr.ai/main/en/version3.x/pipeline_usage/PP-StructureV3.html) candidate. Both use the same fixtures and scoring. The candidate uses Paddle OCR for the shared header rules and Paddle's table output for line items. Its adapter requires a recognizable description and amount column and skips merged-cell tables.

## Compare against the standalone Tesseract regex run

Run the comparison from the app repository with Docker Desktop running and the local extraction image built. Point `-BenchmarkRepo` at the [InvoiceParser Pro benchmark](https://huggingface.co/datasets/drew-ipp/invoice-extraction-benchmark) checkout that contains your existing `predictions.json`.

```powershell
.\tools\invoice_benchmark\run_ipp_comparison.ps1 -BenchmarkRepo 'C:\Users\dilee\dilee_repos\tesseract_01\invoice-extraction-benchmark'
```

The script checks the corpus files against the manifest hashes before running our deployed OCR + rules extraction code, including its recovery steps. It uses a temporary container and does not create upload jobs. Both predictions go through the benchmark's own scorer. The script prints a side-by-side summary and keeps the predictions and per-document reports in a timestamped folder under `.local-runs/ipp-comparison`. To check setup quickly, pass `-DocumentId clean-us-clean-simple,hard-wrong-vat-amount,photo-perspective-mild`.

Report the two Tesseract versions with the scores. This is an end-to-end comparison on the synthetic corpus. The regex runner used Tesseract 5.4.0.20240606 and the app image used 5.3.0 in the smoke test. The app export maps fields already present in the worker output and leaves unsupported fields empty. The scorer defaults an omitted document type to invoice and an omitted discrepancy flag to false. These defaults do not show that the app can classify documents or detect inconsistent totals.

### Run the same corpus through LayoutLMv3

From the app repository, build the dedicated CPU benchmark image. The first build installs the model dependencies and may take several minutes.

```powershell
docker build --target layoutlmv3 -f services/extraction/Dockerfile -t invoice-ipp-layoutlmv3:latest .
```

Use the same command as the rules comparison and add `-Pipeline layoutlmv3`.

```powershell
.\tools\invoice_benchmark\run_ipp_comparison.ps1 -BenchmarkRepo 'C:\Users\dilee\dilee_repos\tesseract_01\invoice-extraction-benchmark' -Pipeline layoutlmv3
```

The script uses the selected 600-update checkpoint recorded in `.local-runs/layoutlmv3-checkpoint-study/candidate-600.json` and checks its SHA-256. You can specify a different fine-tuned checkpoint with `-Checkpoint`. The temporary container runs offline, reads the existing local model cache, and records the checkpoint revision in `app-predictions.json`. Use `-DocumentId clean-us-clean-simple` for a one-invoice smoke test. The running app and its database are unaffected.

Both app pipelines use live Tesseract OCR and this benchmark's scorer. Compare the LayoutLMv3 reports with the app OCR + rules results below, or rerun both configurations with the same image dependencies. The rules pipeline includes its deployed table and header recovery. LayoutLMv3 uses its deployed inference and row reconciliation. This is a comparison of application pipelines on the synthetic corpus. The DocILE study separately compares frozen methods on shared cached OCR.

#### LayoutLMv3 results on the full synthetic corpus

The December 14, 2026 run completed all 181 documents with the selected 600-update checkpoint (`aaac79a53e92660713625038f3e920620c324bf4f560258011f9f1cc0b1fa649`). Both app runs used Tesseract 5.3.0 and the same manifest and benchmark scorer. The standalone regex run used Tesseract 5.4.0.20240606.

| Measure | App OCR + LayoutLMv3 | App OCR + rules | Standalone regex |
| --- | ---: | ---: | ---: |
| Correct key header fields | 405 / 1,576 (25.7%) | 1,024 / 1,576 (65.0%) | 1,213 / 1,576 (77.0%) |
| Invoices with all key headers correct | 0 / 181 | 16 / 181 | 76 / 181 |
| Mean line-item F1 on 179 eligible invoices | 0.110 | 0.742 | 0.632 |
| Invoices with all line items correct | 0 / 179 | 124 / 179 | 105 / 179 |
| Inconsistent invoices flagged | 0 / 5 | 0 / 5 | 0 / 5 |

Compared with the app rules pipeline, LayoutLMv3 had higher line-item F1 on 7 invoices, tied on 35, and had lower F1 on 137. Its export contained 1,542 rows, including 1,200 without a usable amount and 462 without a description. The corresponding app rules counts were 1,161, 36, and 18. The scorer needs both a matching description and amount to credit the row. The missing-value counts describe the exported rows, including extra rows.

The two app runs compare what each deployed pipeline produces. The rules pipeline includes the financial and table recovery described here. LayoutLMv3 uses its model predictions and row reconciliation. The benchmark measures extracted descriptions and amounts on synthetic invoices. The primary DocILE result uses a different corpus and scores field localization and row membership under the [research protocol](EVALUATION_PROTOCOL.md).

The [fine-tuning follow-up](LAYOUTLMV3_FINETUNING.md) traces missing line-item amounts through OCR, model rows, and the export.

### Financial header recovery on the full corpus

The OCR + rules worker now checks aligned footer rows for printed subtotal, tax, and grand total. It retains the printed label and a source box around each value. It also links supported explicit currency codes and currency markers. A bare dollar sign can stay unresolved, and conflicting values may require review. This step reads the printed values and does not check whether the invoice arithmetic reconciles.

The December 14, 2026 comparison scored all 181 documents with the same corpus manifest and scorer. The app used Tesseract 5.3.0 for both runs. The standalone regex run used Tesseract 5.4.0.20240606.

| Measure | App before | App after | Standalone regex |
| --- | ---: | ---: | ---: |
| Correct key header fields | 506 / 1,576 (32.1%) | 889 / 1,576 (56.4%) | 1,213 / 1,576 (77.0%) |
| Invoices with all key headers correct | 0 / 181 | 7 / 181 | 76 / 181 |
| Currency | 5 / 179 | 73 / 179 | 126 / 179 |
| Subtotal | 0 / 179 | 108 / 179 | 112 / 179 |
| Tax | 5 / 179 | 98 / 179 | 108 / 179 |
| Total | 7 / 179 | 121 / 179 | 124 / 179 |
| Mean line-item F1 | 0.742 | 0.742 | 0.632 |
| Inconsistent invoices flagged | 0 / 5 | 0 / 5 | 0 / 5 |

All 383 new correct headers came from the four target fields, with no previously correct header lost. Line-item predictions were identical across the app runs. The app scored 55/179 invoice dates and 25/140 due dates, compared with 149/179 and 110/140 in the regex run. Arithmetic validation remains a separate review feature.

### Date recovery on the full corpus

The app looks for invoice and due date labels on aligned OCR rows, including separate columns. It keeps the printed date and its source box. The benchmark uses an ISO date when the day and month are resolved by the printed format, another date on the invoice, or US address evidence. When the order remains ambiguous, it keeps the printed value for review and exports an empty date to the scorer.

The full rerun used the same 181 documents, manifest, scorer and Tesseract versions as the financial header comparison.

| Measure | App before date recovery | App after date recovery | Standalone regex |
| --- | ---: | ---: | ---: |
| Invoice date | 55 / 179 (30.7%) | 127 / 179 (70.9%) | 149 / 179 (83.2%) |
| Due date | 25 / 140 (17.9%) | 88 / 140 (62.9%) | 110 / 140 (78.6%) |
| Correct key header fields | 889 / 1,576 (56.4%) | 1,024 / 1,576 (65.0%) | 1,213 / 1,576 (77.0%) |
| Invoices with all key headers correct | 7 / 181 | 16 / 181 | 76 / 181 |
| Mean line-item F1 | 0.742 | 0.742 | 0.632 |

The paired comparison gained 83 correct invoice dates and 66 correct due dates. Eleven previously correct invoice dates and three previously correct due dates were empty in the new export, for a net gain of 135 fields. Line-item predictions were identical across all 181 documents.

## Fixture plan

- **Regression.** Seven pinned [Drew-IPP benchmark](https://huggingface.co/datasets/drew-ipp/invoice-extraction-benchmark) cases cover tax, dual currency, several pages, photography, fax, and an incorrect printed VAT amount. Two optional local JPEGs cover wrapped numbered descriptions and a low-contrast shaded table.
- **Holdout.** Eight separate public cases cover layout variation, withholding tax, negative amounts, degraded scans and photos, handwriting, and an omitted invoice number. Run them after freezing the candidate configuration. The runner rejects manifest variants with the same source document across splits.
- **Scoring.** An exact row matches its description and all annotated cells. Text comparisons ignore case and whitespace. Amounts are compared numerically and accept documented alternates. Ambiguous numeric dates receive no exact-match credit. Missing and extra rows are counted separately. Most public line items annotate description and amount. The two local JPEGs also score item reference, quantity, and unit price.

## Regression results on CPU

| Regression case | Tesseract worker exact rows | PP-StructureV3 exact rows |
| --- | ---: | ---: |
| Tax-exclusive VAT column | 5 / 5 | 0 / 5 |
| Zero-rated tax | 1 / 1 | 0 / 1 |
| USD/ZAR | 3 / 3 | 0 / 3 |
| Three-page invoice | 14 / 35 | 26 / 35 |
| Perspective photo | 0 / 4 | 0 / 4 |
| Fax scan | 4 / 4 | 0 / 4 |
| Printed VAT discrepancy | 3 / 4 | 0 / 4 |
| Local wrapped table | 10 / 10 | 0 / 10 |
| Local shaded table | 0 / 11 | 0 / 11 |
| **Total** | **40 / 77** | **26 / 77** |

The worker scored 110 of 217 annotated cells and 12 of 46 header values. PP-StructureV3 scored 52 of 217 annotated cells and 16 of 46 header values. Both used the same verified fixtures and answer keys. The worker spent 11.36 seconds on inference and 0.24 seconds on startup. PP-StructureV3 spent 291.69 seconds on inference and 4.12 seconds on startup.

PP-StructureV3 identified 11 candidate rows on the shaded invoice. Nine extracted amounts matched the annotated amounts when counted without row alignment. None of the descriptions matched exactly, so the row scorer awarded no exact rows. On the tax-exclusive invoice, Paddle found two table regions and neither had a heading the adapter recognized as a description. Paddle emitted rows on two invoices and improved the three-page case. On this suite the current Tesseract worker remains the stronger default for line items. The standalone Paddle candidate was evaluated on regression only.

## Targeted continuation-page fallback

The benchmark's fallback engine starts with the Tesseract worker result. For a multi-page invoice, it invokes Paddle only on pages with a recognized table heading and either no Tesseract rows or a balance-forward amount mapped as an item. It can fill an empty page with unambiguous description-and-amount pairs. On a populated page it removes the balance-forward entries and extends a description only when the two engines agree on a unique amount and Paddle's description starts with the original text. It keeps the baseline header values and records targeted page numbers and edit counts.

On the nine regression invoices the fallback scored **55 of 77** exact rows, up from **40 of 77** for the worker. The three-page invoice was the only case to trigger and improved from **14 of 35** to **29 of 35**. All three pages triggered. The fallback extended 15 descriptions and removed four balance-forward entries. Unmatched predicted rows fell from 28 to 9 overall. Inference took 136.68 seconds, including the lazy Paddle startup, compared with 11.36 seconds for the worker.

We recorded the fallback source and Docker image fingerprints before opening the eight holdout invoices. Both engines scored **30 of 48** exact rows and emitted 12 unmatched rows. The trigger fired on zero holdout invoices, including the two-page invoice. This checks that routing preserved the baseline on these layouts. Accuracy on fresh layouts that trigger the fallback remains unmeasured.

To repeat this regression, use the same offline Paddle command below with `--engine fallback` and a new output path, then compare that report to the original baseline. The first targeted document includes lazy Paddle startup in its timing.

### Additional multi-page cases

We screened five fresh documents from the same pinned Drew-IPP corpus using Tesseract output and the frozen trigger. We then scored the four controls against the publisher's answer keys after verifying each fixture hash. These are new documents within the same synthetic corpus.

| Control | Tesseract exact rows | Fallback exact rows |
| --- | ---: | ---: |
| Two-page ZA | 11 / 20 | 11 / 20 |
| Three-page GB | 33 / 36 | 33 / 36 |
| Four-page ZA | 0 / 58 | 0 / 58 |
| Five-page DE | 0 / 72 | 0 / 72 |
| **Total** | **44 / 186** | **44 / 186** |

The frozen trigger fired on none of the controls. On the four- and five-page invoices, Tesseract emitted zero line items and the table-heading rules found no recognized headings. That exposes a limitation of requiring a heading before the fallback can run.

The six-page ZA invoice triggered on all six pages. Exact rows increased from **88 of 98** to **97 of 98**, and unmatched predictions fell from **20 to 1**. The fallback extended nine descriptions and removed ten balance-forward entries. It added no rows and preserved the header result. Inference increased from **5.17 seconds to 191.10 seconds** on CPU. This shows a gain on one fresh triggered document in the same synthetic corpus. The control failures still expose the heading-detection limitation.

To reproduce the cached, offline comparison from the repository root, use the command below. The script verifies the existing fallback freeze and saves both reports in a fresh ignored directory.

```powershell
.\tools\invoice_benchmark\run_continuation.ps1 -Cohort extended
```

Use `-Cohort short` to repeat the four controls. Add `-DownloadFixtures` to populate a missing public cache during the baseline step. Both fallback runs always use offline mode.

### Recovering empty PDF pages from selectable text

The four- and five-page failures contained selectable headings that the raster OCR missed. A separate benchmark candidate feeds the PDF text and word positions into the existing line-item rules on pages with zero Tesseract rows. It accepts a page when it yields at least two description-and-amount rows after excluding carry-forward balances. Existing header values and populated pages are preserved. The candidate runs without Paddle and applies only to multi-page PDFs.

| Case or split | Tesseract exact rows | With PDF text recovery |
| --- | ---: | ---: |
| Four-page ZA | 0 / 58 | 52 / 58 |
| Five-page DE | 0 / 72 | 64 / 72 |
| Four development cases | 44 / 186 | 160 / 186 |
| Three fresh multi-page holdout cases | 43 / 288 | 140 / 288 |
| Eight-page NA within that holdout | 0 / 110 | 97 / 110 |

The remaining two holdout invoices scored the same because Tesseract had rows on all their pages. On the eight-page invoice the candidate emitted 110 rows, including 97 exact matches and 13 unmatched predictions. The isolated recovery step took 73 ms on that file. The entire holdout ran in 17.49 seconds with recovery and 16.99 seconds with Tesseract alone. This evaluation uses pinned synthetic PDFs and the benchmark's exact-row metric. The app now uses the validated PDF text recovery policy on empty pages after its Tesseract pass. The production worker records row provenance and source boxes for the review screen. The benchmark continues to use its frozen baseline and candidate implementations.

From the repo root, repeat the paired checks offline with cached files. Use `-DownloadFixtures` to fetch the public fixtures if the cache is missing.

```powershell
.\tools\invoice_benchmark\run_continuation.ps1 -Cohort short -NativePdf
.\tools\invoice_benchmark\run_continuation.ps1 -Cohort native-holdout -NativePdf
```

## Run locally with PowerShell

From the repo root with Docker Desktop running, build the worker image and the separate candidate. Skip the image builds if the images you need are already available. The warm-up mounts only the benchmark code and model cache. The offline regression also mounts the current extraction source, which supplies the rasterizer even when the image was built on an older worker. The candidate build, initial model download, and CPU run may each exceed five minutes.

```powershell
docker build -t invoice-benchmark-worker -f services/extraction/Dockerfile .
if ($LASTEXITCODE -ne 0) { throw 'Worker image build failed.' }
docker build -t invoice-benchmark-paddle -f tools/invoice_benchmark/Dockerfile.paddle tools/invoice_benchmark
if ($LASTEXITCODE -ne 0) { throw 'Candidate image build failed.' }

New-Item -ItemType Directory -Force .local-runs/app04-edge, .local-runs/invoice-benchmark | Out-Null
$tool = (Resolve-Path tools/invoice_benchmark).Path
$src = (Resolve-Path services/extraction).Path
$cache = (Resolve-Path .local-runs/app04-edge).Path
$out = (Resolve-Path .local-runs/invoice-benchmark).Path

$mounts = @(
  '--mount', "type=bind,source=$tool,target=/app/tools/invoice_benchmark,readonly",
  '--mount', "type=bind,source=$src,target=/app/services/extraction,readonly",
  '--mount', "type=bind,source=$cache,target=/cases",
  '--mount', "type=bind,source=$out,target=/output"
)
$model = @('--mount', 'type=volume,source=invoice-paddle-models,target=/root/.paddlex')

# Cache weights before giving the container access to any invoice files.
docker run --rm --shm-size 1g @model --mount "type=bind,source=$tool,target=/app/tools/invoice_benchmark,readonly" `
  invoice-benchmark-paddle python -c "from tools.invoice_benchmark.paddle_candidate import PaddleCandidate; PaddleCandidate()"
if ($LASTEXITCODE -ne 0) { throw 'Candidate setup failed.' }
```

If the public cache is empty, use the network-enabled public-only baseline once to fetch the pinned files. The development machine already has the regression cache.

```powershell
docker run --rm @mounts invoice-benchmark-worker python -m tools.invoice_benchmark run `
  --engine baseline --split regression --cache /cases --download --output /output/public-baseline.json
```

Run inference offline. Use the private options on the development machine, where the matching JPEGs and the ignored answer key are available. For a public-only run, omit the two private arrays from both benchmark commands.

```powershell
$privateDirectory = Join-Path $env:USERPROFILE 'Downloads'
$privateMounts = @(
  '--mount', "type=bind,source=$privateDirectory/actual-invoice-3.0.jpg,target=/private/actual-invoice-3.0.jpg,readonly",
  '--mount', "type=bind,source=$privateDirectory/actual-invoice-4.jpg,target=/private/actual-invoice-4.jpg,readonly"
)
$privateArgs = @('--private-dir', '/private', '--private-answers', '/output/private-cases.json')

docker run --rm --network none @mounts @privateMounts invoice-benchmark-worker `
  python -m tools.invoice_benchmark run --engine baseline --split regression --cache /cases `
  @privateArgs --output /output/worker-regression.json

docker run --rm --network none --shm-size 1g @mounts @privateMounts @model invoice-benchmark-paddle `
  python -m tools.invoice_benchmark run --engine paddle --split regression --cache /cases `
  @privateArgs --output /output/paddle-regression.json

py -m tools.invoice_benchmark compare `
  .local-runs/invoice-benchmark/worker-regression.json `
  .local-runs/invoice-benchmark/paddle-regression.json
```

The offline pilot uses end-to-end wired and wireless table recognition and disables optional region detection and table orientation classification. It caps raster pages at 1,400 pixels on the longest edge and caps OCR detection at 960 pixels. The Tesseract baseline retains its existing raster settings. On PaddleX 3.3.13 it skips eager initialization of the unused chart model and both separate cell detectors. These settings reduce memory use after Docker killed the first attempt with exit code 137. The existing image and named model cache can be reused because benchmark code is mounted at runtime.

On the development machine, `baseline-regression.json` can substitute for `worker-regression.json` when using the same fixture set and answer key. Choose a new output filename for each rerun. The comparison checks the plan, fixture hashes, and answer-key hashes. Review exact rows, extra rows, header accuracy, and runtime. Once the configuration is frozen, fetch the holdout using the public-only download command with `--split holdout` and a new output path, then run the same pair on holdout with the private options omitted.

## DocILE unseen-layout follow-up

The frozen EVAL-02 results remain the reference. This exploratory replay applies a separate line-item policy to cached LayoutLMv3 predictions. It uses no new OCR or model inference and does not affect application extraction.

We selected the policy on the 48 EVAL-01 tuning invoices. Of those, 45 had eligible line-item labels. The policy filters numeric predictions using the baseline's quantity and amount patterns, drops descriptions that match known headings or total labels, and keeps the highest-confidence value per field type within each predicted row and page. It preserves the surviving text, bounding boxes, and row IDs. This raised tuning micro-F1 from **42.61%** to **44.90%**. Confidence thresholds alone and routing to rules on clearly detected tables did not beat the original model on this sample.

We then replayed the selected policy on the original 91 unseen-layout invoices. The pinned DocILE matcher reproduced the original per-invoice counts for both methods. All three results below use the same 83 line-item-eligible invoices and 728 gold fields.

| Method | True positives | False positives | False negatives | LIR micro-F1 |
| --- | ---: | ---: | ---: | ---: |
| Frozen OCR rules | 176 | 103 | 552 | 34.96% |
| Frozen LayoutLMv3 | 348 | 966 | 380 | 34.08% |
| LayoutLMv3 with line-item filtering | 309 | 745 | 419 | 34.68% |

Filtering reduced false positives by 221 and recovered 39 fewer true fields than the original model. The observed gain over LayoutLMv3 was **0.60 percentage points**, with a paired 95% bootstrap interval of **−1.36 to +2.37 points**. The result remained 0.28 points below the rules. The original unseen results and error analysis were already available when this follow-up began. An independent set of layouts is needed to confirm a gain. The Drew-IPP holdout above measures the application pipeline with a different scoring protocol.

### Reproduce from cached predictions

From the repository root in PowerShell, use the BASE-02 tuning run and the completed EVAL-02 reserved run. The first command saves the selected policy and hashes the runner and evaluation freeze. The second command applies only that selection and verifies original attempt hashes and official baseline counts. Use new output paths on reruns.

```powershell
$rules = '.local-runs/base02/base02-27ab27eed4c44a46876c93835edafc48'
$base = '.local-runs/eval02/reserved-v1'
$out = '.local-runs/docile-lir-followup'
.\.venv-data05\Scripts\python.exe -m tools.docile_lir_compare tune `
  --rules-run $rules --output "$out/tuning-v2.json"
if ($LASTEXITCODE -eq 0) {
  .\.venv-data05\Scripts\python.exe -m tools.docile_lir_compare replay `
    --selection "$out/tuning-v2.json" --reserved-run $base --output "$out/unseen-v1.json"
}
```
