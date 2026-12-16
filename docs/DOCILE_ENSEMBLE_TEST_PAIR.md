# Secondary DocILE experiment with frozen models

## Research scope

The primary [four-field comparison](results/official-docile/README.md) compares a fine-tuned
LayoutLMv3 pipeline with OCR + rules on the same invoices and cached OCR. Its recorded
zero-shot portal scores are 29.96% and 7.17%. That comparison measures the difference
between two systems. Estimating a fine-tuning effect alone requires holding the rest of
the pipeline constant. Report the original checkpoint provenance separately when discussing
[benchmark eligibility](https://docile.rossum.ai/static/docile_rules_and_prize_eligibility.pdf).
The portal's ability to score a file does not establish compliance.

This experiment combines two existing [organizer baselines](https://github.com/rossumai/docile/tree/main/baselines)
at prediction time. No weights, gradients or training labels pass between models. Both
checkpoints remain fixed. RoBERTa supplies candidate fields and row IDs. At the 0.99
cutoff, a lower-confidence field survives when LayoutLMv3 agrees on its type, page
and exact nonempty OCR character centers. Both test variants use the [description,
schedule and SPOTS rules](DOCILE_ENSEMBLE_TRIAL.md). The second adds [guarded date
splitting](DOCILE_BOUNDARY_ROWS.md). The learned row model and weekday rule are excluded.

The benchmark permits development on validation data, prohibits external document training
data and models trained on it, and prohibits manual edits to test predictions. The planned
pair uses the organizer-supplied synthetic RoBERTa-base and DocILE-pretrained LayoutLMv3
checkpoints, cached DocILE OCR and automated rules. The previous blind LayoutLMv3
column-merge export supplies the secondary boxes. The date filter is applied exactly once.
No new LayoutLMv3 inference or external document weights are needed. These tools do not
upload files or access an RRC account.

## Validation ablation

These micro-F1 scores come from the previously inspected validation set. The first three
rows have identical post-processing including guarded date splitting. The first row keeps
every cleaned RoBERTa field. The second applies the 0.99 cutoff alone. The third adds
LayoutLMv3 agreement. Comparing the third and second rows isolates the agreement step.

| Candidate selection and corrections | All 500 | Unseen 124 | Strict 108 |
| --- | ---: | ---: | ---: |
| RoBERTa, all cleaned candidates | 74.5690% | 48.1044% | 45.2983% |
| RoBERTa, confidence only | 74.0666% | 47.9597% | 44.8609% |
| Confidence or LayoutLMv3 agreement, priced | 75.7694% | 49.8003% | 46.9231% |
| Confidence or LayoutLMv3 agreement, no date split | 73.4127% | 49.8003% | 46.9231% |

The unseen agreement gain was 1.84 percentage points over confidence alone. The descriptive
95% interval from 10,000 paired layout resamples was 0.68 to 3.25 points. The date correction's
overall gain came from one familiar layout. Keep the official zero-shot comparison separate.
The blind pair isolates date splitting within the ensemble. It cannot test fine-tuning.

## Local workflow

Run from the repository root in an interactive PowerShell terminal. The wrapper uses the
existing data02 interpreter, data05 packages and offline Transformers configuration.
The private default run is `.local-runs/docile-organizer-reproduction/ensemble-pair-20261215-01`.
The cached replay is already there. Repeat it with a fresh directory if needed.

```powershell
.\tools\run_docile_ensemble_pair.ps1 -Stage check -Run ".local-runs/docile-organizer-reproduction/replay-$(Get-Date -Format yyyyMMdd-HHmmss)"
```

The first real inference step is the smoke run.

```powershell
.\tools\run_docile_ensemble_pair.ps1 -Stage smoke
```

The command uses a local `.local-data/docile/pretraining/baselines-roberta-base-with-synthetic-pretraining.zip`
if available. Otherwise it prompts for the DocILE token with hidden input. Enter the token only
at that prompt. The downloader checks the ZIP's validation member against the pinned release,
then reads only checkpoint and tokenizer members via HTTP ranges. It ignores optimizer state
and executable files. Keep the resulting model, manifests and predictions private.

The smoke stage freezes the inputs and code, compares five validation invoices with the
released RoBERTa predictions and exports five blind documents. Smoke files must stay local.
If it succeeds, run the long stage manually with the same run folder.

```powershell
.\tools\run_docile_ensemble_pair.ps1 -Stage full
Get-Content .local-runs/docile-organizer-reproduction/ensemble-pair-20261215-01/full/summary.json
```

Local reproduction checks require identical field boxes and row membership on at least
4/5 smoke and 490/500 full validation documents. The full raw, SPOTS and priced validation
F1 must each be within 0.10 percentage points of their saved scores. I chose these local
tolerances for reproduction checks. A failed gate stops before test inference. Inspect
the validation report before changing any settings. Use a new `-Run` for both smoke and full
if the lock changes. An interrupted full run restarts inference from the beginning.

The full stage checks all 1,000 test IDs against the train and validation splits, runs
RoBERTa once on test and generates `full/ensemble-spots-lir.json` and
`full/ensemble-priced-lir.json`. The final files omit text and private diagnostics.
The export summary contains counts and hashes. Only the portal can supply official scores.
