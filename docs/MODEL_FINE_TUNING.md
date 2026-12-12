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
