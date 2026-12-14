# LayoutLMv3 follow-up

The current app benchmark uses 181 synthetic invoices. App OCR + rules reached **65.0% key-header accuracy** and **74.2% mean line-item F1**. The 600-update LayoutLMv3 app pipeline reached **25.7%** and **11.0%** on the same documents. Use those numbers as development references. The [DocILE study](EVALUATION_PROTOCOL.md) retains its own frozen methods, metrics, and test sets. [Application benchmark](INVOICE_EXTRACTION_COMPARISON.md)

## Trace missing line-item amounts

From the app repository, with the [LayoutLMv3 benchmark image](INVOICE_EXTRACTION_COMPARISON.md#run-the-same-corpus-through-layoutlmv3) built:

```powershell
.\tools\invoice_benchmark\run_ipp_comparison.ps1 -BenchmarkRepo 'C:\Users\dilee\dilee_repos\tesseract_01\invoice-extraction-benchmark' -Pipeline layoutlmv3 -AuditAmounts -DocumentId clean-us-clean-simple,multipage-3p-gb-4,photo-perspective-mild
```

The additional report is `app-predictions-amount-audit.json` in the run folder. It records the corpus manifest and checkpoint fingerprints and verifies that the audit OCR matches the inference input. The trace checks for a known amount anywhere in the document, model line-item fields, and exported rows. Repeated values can satisfy several traces, so the audit cannot establish that an amount belongs to the right row. Use the regular scorer for description-and-amount matching.

| Development invoice | Expected rows | Amount in export | Amount in model rows, absent in export | Amount in OCR, absent in model rows | Amount absent in OCR |
| --- | ---: | ---: | ---: | ---: | ---: |
| Clean US invoice | 3 | 0 | 3 | 0 | 0 |
| Three-page GB invoice | 36 | 5 | 31 | 0 | 0 |
| Mild perspective photo | 4 | 0 | 0 | 4 | 0 |

All 34 expected amounts that appeared in model rows but disappeared from the export also appeared in rows with competing amount predictions. None of the model amount fields on these three cases failed numeric parsing. For the photo, OCR exposed all four expected amounts but the model did not emit any of them as usable line-item amounts. This sample identifies two failure modes to investigate. It does not estimate how common they are across the corpus.

## Amount-column experiment

Add `-ResolveAmountColumns` to the LayoutLMv3 comparison command to run the experimental resolver. It uses recognized table headings and predicted source boxes to remove a competing unit-price span when there is exactly one predicted total in the same OCR row's total column. It skips ambiguous column assignments, currency-labeled headings, and footer rows. The production extractor and original model predictions are unchanged.

| Development invoice | Model mean line-item F1 without resolver | With resolver | Rows with conflicts resolved |
| --- | ---: | ---: | ---: |
| Clean US invoice | 0.00 | 0.86 | 3 |
| Three-page GB invoice | 0.05 | 0.31 | 35 |
| Mild perspective photo | 0.00 | 0.00 | 1 |
| Three-invoice mean | 0.017 | 0.390 | 39 |

The model checkpoint and header results were unchanged. On the photo, the correct line amounts were `2,539.08`, `3,835.25`, `2,167.62`, and `2,790.76`. The model's total-column spans contained `539,08`, `835,25`, `167,62`, and `790,76`. This points to incomplete amount spans, a different failure from competing columns. The three cases informed the resolver and are development evidence. Run it against the wider corpus and a fresh holdout before changing the worker.

A second six-invoice development check compared the same model checkpoint and manifest. Mean line-item F1 rose from 0.000 to 0.368. Four invoices improved. The dual-currency invoice and the moderate-perspective photo stayed at zero. All six exported successfully.

Run the full corpus from the app repository in PowerShell:

```powershell
.\tools\invoice_benchmark\run_ipp_comparison.ps1 -BenchmarkRepo 'C:\Users\dilee\dilee_repos\tesseract_01\invoice-extraction-benchmark' -Pipeline layoutlmv3 -ResolveAmountColumns
```

The previous full LayoutLMv3 baseline took about 6 minutes and 19 seconds before scoring. This experiment checks OCR geometry again, so allow extra time. Compare its reports with the unmodified LayoutLMv3 and OCR + rules runs using the same manifest. The optional `-AuditAmounts` report is useful for a handful of cases and is not needed to score the full comparison.

### Full corpus results

The full run exported all 181 documents using the same 600-update checkpoint, Tesseract version, and input manifest as the unmodified LayoutLMv3 baseline. Its mean line-item F1 rose from **11.0% to 38.9%** on the 179 eligible invoices. In the paired scores, 83 invoices improved, 96 tied, and none declined. Three invoices had all line items correct. Key-header accuracy stayed at **25.7%**.

The resolver selected a total-column span in **709 rows across 127 invoices**. Rows with no usable amount fell from **1,200 to 586** out of 1,542 exported rows. The strongest category gain was on clean invoices, from 13.5% to 63.6% mean line-item F1. Photos improved from 8.8% to 30.8%, below the app rules result of 45.0% for the same photos. App OCR + rules remains the corpus reference at **74.2%** overall. The resolver stays a benchmark option while we prepare a fresh holdout.

## Draft labels for printed line totals

The first batch uses six development invoices and the app benchmark's Tesseract 5.3.0 OCR. Answer amounts find candidate OCR spans. A draft requires one match in the printed line-total column, a matching description on the same OCR row, and consecutive word indices. Each draft keeps the printed text, source box, and word indices. A reviewer should check the invoice and confirm the full printed amount before it enters training. Unresolved rows retain candidate locations for manual review.

| Development invoice | Proposed | Needs manual alignment |
| --- | ---: | ---: |
| Clean US invoice | 3 | 0 |
| Three-page GB invoice | 36 | 0 |
| Mild perspective photo | 2 | 2 |
| Moderate perspective photo | 0 | 4 |
| Mild grayscale scan | 0 | 4 |
| GB credit note | 1 | 0 |
| Total | 42 | 10 |

The two photo drafts include both OCR words of the printed amounts `2 167,62` and `2 790,76`. All 42 proposals passed a check against their stored OCR words and source boxes. The photos share a layout family and should stay in the same split. These counts measure draft coverage on development examples.

Visual review confirmed all 42 proposals and aligned the 10 queued cases to their printed rows. The reviewed development file is `.local-runs/layoutlmv3-training-labels/20261214-104658-148/reviewed-amount-labels.json`. It contains 52 line-total spans across six invoices, linked to the original input and OCR fingerprints. Words outside those spans are unannotated. Use a training loss that masks those words when mixing this batch with fully labeled data.

Run from the app repository in PowerShell with the existing benchmark image:

```powershell
$repo = (Get-Location).Path
$corpus = (Resolve-Path 'C:\Users\dilee\dilee_repos\tesseract_01\invoice-extraction-benchmark\corpus\v1').Path
$out = (New-Item -ItemType Directory -Path ".local-runs/layoutlmv3-training-labels/$(Get-Date -Format 'yyyyMMdd-HHmmss-fff')").FullName
docker run --rm --pull never --network none `
  --volume "${corpus}:/corpus:ro" --volume "${out}:/output" `
  --volume "${repo}/tools:/app/tools:ro" --volume "${repo}/services/extraction:/app/services/extraction:ro" `
  invoice-ipp-layoutlmv3:latest python -B -m tools.invoice_benchmark.draft_amount_labels `
  --corpus /corpus --output /output/amount-label-drafts.json `
  --doc-id clean-us-clean-simple --doc-id multipage-3p-gb-4 `
  --doc-id photo-perspective-mild --doc-id photo-perspective-moderate `
  --doc-id scan-grayscale-scan-mild --doc-id credit-note-minus-gb
```

## Candidate training and evaluation

The local synthetic pilot is frozen in `.local-runs/layoutlmv3-holdout/synthetic-pilot-v1`. It contains 12 single-page invoices, 48 line items, and four layout families with one digital PDF, one simulated scan, and one rotated JPEG per family. The freeze pins the input manifest, source hashes, generator and InvoiceParser Pro scorer. Its layout families and source hashes are disjoint from the 181 development cases. This small, synthetic pilot measures transfer to its four layouts. Keep it out of training and checkpoint selection, and open its scores after freezing the candidate.

Run the first warm-start experiment from the app repository in PowerShell. The check validates the DocILE split, the 600-update checkpoint, source digests, and the reviewed-label windows without running training.

```powershell
$trainingArgs = @(
  '--corpus', 'C:\Users\dilee\dilee_repos\tesseract_01\invoice-extraction-benchmark\corpus\v1',
  '--reviewed', '.local-runs/layoutlmv3-training-labels/20261214-104658-148/reviewed-amount-labels.json'
)
$python = '.\.venv-data02\Scripts\python.exe'
& $python -B -m research.model.train_reviewed_amounts @trainingArgs --check
```

After the check passes, run one update to exercise training and checkpoint saving. Use a fresh output directory for each run.

```powershell
& $python -B -m research.model.train_reviewed_amounts @trainingArgs --steps 1 --output '.local-runs/layoutlmv3-amount-followup/smoke-1'
```

For the paired experiment, omit `--steps` to use one update per reviewed window. Each mixed update combines one fully labeled DocILE fitting page with one reviewed window at loss weight 0.25. The reviewed window supervises only the first subwords of confirmed line total words. The control starts from the same checkpoint and replays the same DocILE fitting updates without the reviewed-window loss. Both use a fresh optimizer at learning rate `1e-5`. They print progress for every update.

```powershell
& $python -B -m research.model.train_reviewed_amounts @trainingArgs --output '.local-runs/layoutlmv3-amount-followup/mixed-1'
& $python -B -m research.model.train_reviewed_amounts @trainingArgs --control --output '.local-runs/layoutlmv3-amount-followup/control-1'
```

Use the inspected 181-invoice development benchmark to score both new checkpoints with the same extraction settings as the 600-update reference. For example, pass the absolute path to either new `invoice-model.safetensors` to `run_ipp_comparison.ps1 -Pipeline layoutlmv3 -Checkpoint`. Training loss checks whether the update ran. The development benchmark measures whether extraction improved.

### Eight-update development results

All three runs used the same 181-invoice manifest, Tesseract 5.3.0, and amount-column resolver. Every invoice exported successfully. Mean line-item F1 covers 179 eligible invoices.

| Measure | 600-update reference | DocILE-only control | DocILE plus reviewed amounts |
| --- | ---: | ---: | ---: |
| Mean line-item F1 | 38.9% | 36.9% | 8.8% |
| Key headers correct | 405 / 1,576 | 379 / 1,576 | 390 / 1,576 |
| Invoices with all line items correct | 3 | 2 | 0 |
| Exported rows without a usable amount | 586 / 1,542 | 703 / 1,616 | 1,460 / 1,975 |

The two follow-up runs used the same starting checkpoint and the same eight DocILE fitting pages in the same order. The reviewed-amount run fell by 28.1 percentage points against the control. Neither follow-up recovered any scored lines on the two reviewed photos or the reviewed scan. The 600-update reference remains the development leader among these LayoutLMv3 runs. The frozen holdout is still unused.

### Follow-up trace on the reviewed invoices

We replayed the three checkpoints against the cached app OCR and visually reviewed source boxes on the six development invoices. We reproduced the saved benchmark line items on all 18 checkpoint-and-invoice pairs.

| Stage measured against 52 reviewed totals | 600-update reference | DocILE-only control | DocILE plus reviewed amounts |
| --- | ---: | ---: | ---: |
| Correct model BIO tags for the full amount | 44 | 44 | 44 |
| Full decoded amount spans | 44 | 44 | 44 |
| Exact amounts retained in reconciled rows | 44 | 44 | 44 |
| Correct amounts exported from the reviewed source | 44 | 44 | 23 |

The mixed run kept the exact span in each of the 21 affected rows through reconciliation, then exported an empty amount because the row still had distinct competing amount values. Seventeen of the losses were on the three-page invoice, three on the scan, and one on the clean US invoice. For the clean invoice, the mixed model labeled the quantity `2`, unit price `32.00`, and line total `64.00` as amounts. The current resolver handles competing unit-price and total spans, so the extra quantity-column span prevented resolution. On the two perspective photos, the mixed run tagged both parts of all eight printed totals as separate beginnings (`BB`). For example, it emitted `2` and `539,08` separately instead of the full `2 539,08`.

The trace measures source-aligned amounts independently of description matching and uses six invoices that contributed the reviewed labels. The local report is `.local-runs/layoutlmv3-amount-followup/reviewed-stage-trace-with-conflicts.json`.

### Quantity-column resolver experiment

The experimental `-ResolveQuantityAmountConflicts` switch includes the original price-column resolver. When a printed table has a recognized quantity column, it also removes competing amount candidates in that column if one parseable candidate belongs wholly to the total column. The extension skips ambiguous totals, unrecognized columns, and fields that cross column boundaries. This switch applies to the benchmark exporter.

On the six reviewed development invoices, replaying the mixed checkpoint increased source-aligned exported totals from **23 to 44 of 52**. The clean invoice's row F1 rose from 50% to 75%. Row F1 stayed at zero on the three-page invoice and the scan despite recovering their totals. The two perspective photos still exported none of their eight reviewed totals.

From the app repository in PowerShell, evaluate the same mixed checkpoint against all 181 development invoices:

```powershell
$benchmark = 'C:\Users\dilee\dilee_repos\tesseract_01\invoice-extraction-benchmark'
$checkpoint = (Resolve-Path '.local-runs/layoutlmv3-amount-followup/mixed-1/invoice-model.safetensors').Path
.\tools\invoice_benchmark\run_ipp_comparison.ps1 `
  -BenchmarkRepo $benchmark -Pipeline layoutlmv3 -Checkpoint $checkpoint `
  -ResolveQuantityAmountConflicts
```

Compare the result with the mixed checkpoint's **8.8%** mean line-item F1 from the original resolver. If the wider results warrant testing it on the reference checkpoint, run the same command with `-Checkpoint` omitted and compare with **38.9%**. Split-token recovery remains a separate experiment.

#### Full development results

With the same mixed checkpoint, manifest, and Tesseract version, the quantity-column extension raised mean line-item F1 from **8.8% to 29.8%** on 179 eligible invoices. Of these, 79 improved and 100 tied. All 181 invoices exported, and no invoice had every line correct. Across the 1,975 exported rows, missing amounts fell from **1,460 to 1,088**. Headers and descriptions matched the previous export, including **390 of 1,576** correct key header fields.

With the same quantity-column extension, the 600-update reference reached **40.3%** mean line-item F1, up from **38.9%** with its original resolver. Eleven invoices improved, 168 tied, and none regressed. The number of invoices with every line correct rose from three to four. Rows without a usable amount fell from 586 to 574 out of 1,542, and key header accuracy remained **405 of 1,576 (25.7%)**.

Under identical post-processing, the reference leads the mixed checkpoint by **10.5 percentage points**. The two within-checkpoint comparisons measure the resolver's impact on development invoices. The reference with the quantity-column extension is the leading LayoutLMv3 development configuration. Preserve it as the comparison point for a separate split-token experiment before scoring the frozen holdout.

### Split-amount experiment

The optional `-RecoverSplitAmounts` switch joins adjacent OCR thousands groups and decimal digits within a recognized line-total column. The model must anchor the rightmost fragment, and competing fragments must belong to the same extracted row. For example, when the model emits `539,08` from a printed `2 539,08`, the exporter can use both source words and their combined box. Recovery runs before the amount-column resolver. It does not construct a field for an unanchored total.

On the two perspective photo fixtures, the Docker smoke run repaired seven split spans and exported six of eight complete totals that were previously absent. The mild photo improved from zero to two matched rows and 44% row F1. The moderate photo exported all four complete totals, but its descriptions and row grouping still yielded zero matched rows. Mean row F1 across the two fixtures rose from 0% to 22%.

From the app repository, run the 181-invoice development benchmark with the same 600-update checkpoint as the **40.3%** reference:

```powershell
$benchmark = 'C:\Users\dilee\dilee_repos\tesseract_01\invoice-extraction-benchmark'
.\tools\invoice_benchmark\run_ipp_comparison.ps1 `
  -BenchmarkRepo $benchmark -Pipeline layoutlmv3 `
  -ResolveQuantityAmountConflicts -RecoverSplitAmounts
```

To rerun only the two perspective photos, add `-DocumentId photo-perspective-mild,photo-perspective-moderate`. The export report records touched rows per invoice under `split_amount_recovery_rows`. Review exported amounts and line-item F1 together. The benchmark matches both the description and the amount.

#### Full development results

With the same 600-update checkpoint, invoice manifest, and quantity-column resolver, split-amount recovery raised mean line-item F1 from **40.3% to 49.5%** on 179 eligible invoices. Thirty invoices improved, 149 tied, and none declined. All 181 exported successfully. The recovery step touched 126 rows across 33 invoices. Rows without an exported amount fell from 574 to 518 out of 1,542, and the number of invoices with every line correct rose from four to six. Key header accuracy stayed at **405 of 1,576 (25.7%)**. Photo F1 rose from 32.4% to 41.3%, and scan F1 from 49.4% to 62.8%.

The 600-update checkpoint with quantity-column resolution and split-amount recovery is the selected LayoutLMv3 configuration for the frozen synthetic pilot. Compare it with the app's OCR + rules on the same pilot. Also score the 600-update checkpoint with the quantity-column resolver alone if measuring the contribution of split-amount recovery on the pilot. The pilot remains unused at candidate selection.

### Run the frozen pilot

From the app repository in PowerShell:

```powershell
$benchmark = 'C:\Users\dilee\dilee_repos\tesseract_01\invoice-extraction-benchmark'
.\tools\invoice_benchmark\run_synthetic_holdout.ps1 -BenchmarkRepo $benchmark -Check
.\tools\invoice_benchmark\run_synthetic_holdout.ps1 -BenchmarkRepo $benchmark
```

The first command verifies the frozen manifest, all 12 source hashes, the pinned scorer, and the selected checkpoint without running extraction. The second scores app OCR + rules and the selected LayoutLMv3 candidate using the same local Docker image and offline OCR setup. Its `Reports:` directory contains both prediction exports, both score reports, a comparison CSV, and the run fingerprints. All 12 invoices are counted, including export failures. The 181-invoice regex score belongs to the development benchmark. The pilot comparison uses the app OCR + rules pipeline on the frozen invoices.

If interrupted, add `-ResumeRun` with the run's `Reports:` directory to reuse verified exports and the original Docker image. The runner derives a scorer manifest in that directory and supplies the document kind and unscored flag metadata expected by the pinned scorer. The frozen manifest, source files, and scored answers stay byte-for-byte as recorded in the original inputs. Both prediction exports are validated before either set of metrics is printed by the runner.

#### First frozen-pilot results

Both pipelines scored all 12 synthetic invoices and 48 expected line items across the four frozen layout families. The reports are in `.local-runs/layoutlmv3-holdout/results/20261214-120731-472`.

| Measure | App OCR + rules | Selected LayoutLMv3 |
| --- | ---: | ---: |
| Key header fields correct | 70 / 96 (72.9%) | 35 / 96 (36.5%) |
| Mean per-invoice line-item F1 | 20.8% | 1.0% |
| Invoices with every line correct | 2 / 12 | 0 / 12 |
| Export failures | 0 | 0 |
| Description-and-amount rows matched | 10 / 48 | 1 / 48 |

| Layout family | Documents | App OCR + rules mean F1 | Selected LayoutLMv3 mean F1 |
| --- | ---: | ---: | ---: |
| Stacked charges | 3 | 0.0% | 0.0% |
| Leading totals | 3 | 66.7% | 0.0% |
| Split ledgers | 3 | 0.0% | 0.0% |
| Wrapped services | 3 | 16.7% | 4.0% |

OCR + rules produced no rows for eight invoices. LayoutLMv3 exported 111 rows across the pilot, of which 48 contained an amount and one matched the expected description and amount together. Split-amount recovery did not trigger on the pilot. Vendor name was the strongest complementary field for LayoutLMv3, with 11 of 12 correct versus zero for rules. Rules got all 12 invoice totals correct, versus zero for LayoutLMv3.

These scores apply to four synthetic layout families with three documents per family. The 49.5% development score did not transfer to this pilot. Keep OCR + rules as the app default with invoice review. Use the inspected pilot to diagnose missing table coverage and row grouping, and reserve a fresh set of layout families to evaluate changes informed by these results.

#### Row diagnosis on the inspected pilot

Replay five representative invoices using the image and predictions recorded by the pilot run:

```powershell
.\tools\invoice_benchmark\trace_synthetic_rows.ps1 `
  -ScoredRun '.local-runs/layoutlmv3-holdout/results/20261214-120731-472'
```

The trace reproduced both saved exports on all five invoices. It records the visual OCR lines, detected headings, baseline and final rule row counts, and the source boxes of model fields. Pass `-DocumentId` with specific case IDs to trace other inspected invoices.

| Case | What the trace showed |
| --- | --- |
| Stacked charges | OCR captured service names on one line and labeled amounts below. The rules found no shared heading row. The model split names and amounts across separate rows. |
| Split ledgers | OCR placed text from both side-by-side cards on the same visual lines. The rules found no heading row. Model grouping combined fields from separate cards, including two descriptions on one row. |
| Leading totals, digital | OCR found the four column headings and rules extracted all four rows. The model sometimes labeled the unit price as the total. |
| Leading totals, rotated JPEG | All four headings appeared in OCR on different visual lines. The rules found no heading row. The model also separated quantities, descriptions, prices and totals. |
| Wrapped services | Rules detected the heading and emitted four rows. OCR text was garbled in some descriptions, and the model split several wrapped descriptions and associated amounts into separate rows. |

A focused next regression test is the digital and rotated leading-total pair. It can check whether a deskew step or skew-aware heading grouping restores OCR + rules rows without hurting the aligned original. Stacked charges and split ledgers need separate handling for labeled line-item blocks.

#### Deskew trial on leading totals

The offline trial tries six fixed rotations on raster invoices only when the saved OCR + rules export contains zero line items. It accepts a retry when it recognizes all four table headings and finds at least two description-and-total rows. Its ranking uses OCR evidence and does not consult the answer key. It scores line-item values only; it does not alter the app or map rotated source boxes to the original image.

```powershell
.\tools\invoice_benchmark\trace_synthetic_rows.ps1 `
  -ScoredRun '.local-runs/layoutlmv3-holdout/results/20261214-120731-472' `
  -DeskewTrial
```

The `-4` degree retry restored the heading on the rotated JPEG and recovered four of four rows under the pinned IPP scorer, up from zero. All four amounts matched. Only one description matched literally; the other three were shortened, which the scorer's description tolerance accepted. The digital PDF and the grayscale scan were skipped and both retained four scored matches. The trace is `.local-runs/layoutlmv3-holdout/diagnosis/20261214-121929-942/deskew-trial.json`. The terminal's exact-match count uses stricter description matching than the IPP scorer.

## DocILE follow-up on unseen layouts

The planned comparison has three arms: OCR + rules, the original 600-update LayoutLMv3, and the same checkpoint with quantity-column resolution and split-amount recovery. All three need identical OCR words and positions, the four original line-item labels, and the pinned DocILE scorer. Report paired micro-F1 differences both between methods and between the two model configurations. Preserve document groups when drawing the bootstrap replicates.

The development adapter applies the helpers to a copy of the DocILE LIR predictions. It keeps original row IDs, page numbers, and confidence scores. A recovered split amount gets a box that covers the corresponding printed OCR words. The original predictions and official submissions are preserved.

```powershell
$report = '.local-runs/layoutlmv3-checkpoint-study/docile-amount-recovery-tuning-' + (Get-Date -Format 'yyyyMMdd-HHmmss-fff') + '.json'
.\.venv-data05\Scripts\python.exe -B -m tools.evaluate_docile_amount_recovery --output $report
```

This replay uses only the saved tuning predictions. The original reserved comparison already scored all 338 eligible validation invoices, including the 91 primary unseen-layout invoices. The other 162 reserved documents were outside the original invoice eligibility criteria. The official test was also evaluated. A fresh confirmatory comparison needs a new eligible cohort with source-localized line-item labels and verified separation from all previous fitting, tuning, and inspected layout families.

The complete replay reproduced the original baseline counts for each of the four selected fields. On 490 LIR-eligible invoices, micro-F1 rose from **40.74% to 40.96%** (a gain of **0.21 percentage points** before rounding). The resolver changed 88 rows across 23 invoices and removed 96 false positives. True positives stayed at 3,747 and false negatives at 2,253. Exact matching rows rose from 521 to 526. Split-amount recovery did not fire on this tuning cohort. These are development results, with no fresh-layout claim.

#### Manually review new rotated photos

Put a few fresh JPEG or PNG invoices in a directory with one upright control. Choose photos with readable table headings and examples tilted in both directions. Run from the app repository:

```powershell
.\tools\invoice_benchmark\review_deskew_photos.ps1 -PhotoDirectory '.local-runs/fresh-deskew-photos'
```

The runner uses the local benchmark image offline and writes `review.json` and annotated PNGs under the printed reports path. The JSON records the original OCR + rules rows and any deskewed rows. Blue outlines mark descriptions and red outlines mark totals. They are mapped back into the original OCR image's coordinate system. Check each recovered row against the source for a complete description, the correct amount and row order, and aligned highlights. Verify that the upright control keeps its rows and skips deskew. This is an offline preview of the mapping for review UI integration.

1. Inspect rows with competing model amounts. Check whether unit prices and line totals were given the same label before deciding what to change in row assembly.
2. Add source-box annotations for due date, subtotal, and tax. Confirm final line amounts are distinguished from unit prices and alternate-currency values. Check OCR word alignment and label coverage before training.
3. Use matching Tesseract words and page images for candidate training and evaluation. Keep layout families and variants of the same invoice together when splitting data. Use the inspected 181 invoices for development checks.
4. After freezing the candidate, run app OCR + rules, the 600-update checkpoint, and the fine-tuned checkpoint with and without amount-column resolution on identical holdout inputs. Score each export against the frozen manifest with the pinned InvoiceParser Pro scorer. Report header accuracy, mean line-item F1, fully correct line-item invoices, and failures.
