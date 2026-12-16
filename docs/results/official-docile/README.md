# Official DocILE blind-test results

[Results index](../README.md) · [Local DocILE results](../local/docile.md) · [Export and scoring guide](../../MODEL_FINE_TUNING.md#official-docile-blind-test)

The Robust Reading Competition portal scored the two original **Task 2 LIR** submissions on the same 1,000 official test documents. The local test ZIP had all PDFs and cached OCR and zero IDs shared with the training or validation release. Both methods used the same cached OCR and submitted four field types: description, quantity, gross unit price, and gross amount. The LayoutLMv3 checkpoint was selected on development and frozen at 600 updates before blind inference. [Official LIR task](https://rrc.cvc.uab.es/?ch=26&com=tasks)

## Portal scores

| Official cohort | OCR + rules F1 | LayoutLMv3 F1 | F1 gain | OCR + rules AP | LayoutLMv3 AP |
| --- | ---: | ---: | ---: | ---: | ---: |
| Full test set | 11.30% | **31.04%** | **+19.74 pp** | 4.08% | 14.02% |
| Zero-shot layouts | 7.17% | **29.96%** | **+22.79 pp** | 2.81% | 12.80% |
| Few-shot layouts | 5.33% | 30.37% | +25.04 pp | 1.78% | 12.87% |
| Many-shot layouts | 14.25% | 31.72% | +17.47 pp | 5.25% | 14.97% |

The portal's **Default** scores use the full blind test. Its layout slices group documents by the number of training examples in the layout cluster: **zero-shot** has 0, **few-shot** has 1–3, and **many-shot** has 4 or more. F1 measures the balance between precision and recall for localized fields assigned to the correct line item. AP measures the quality of confidence ranking. The model improved both on every reported slice. The zero-shot row is the direct comparison for fresh layouts. [Official scoring and layout slices](https://github.com/rossumai/docile#predictions-format-and-running-evaluation) · [Private model results](https://rrc.cvc.uab.es/?ch=26&com=evaluation&view=method_info&task=2&m=140270)

## Follow-up with amount recovery

The follow-up scored the same 600-update checkpoint with quantity-column resolution and split-amount recovery. All 1,000 original predictions reproduced. Column resolution changed 337 rows and split-amount recovery did not trigger. The public Task 2 default view showed these full-test scores on 14 December 2026. [Task 2 results](https://rrc.cvc.uab.es/?ch=26&com=evaluation&task=2)

| Method | F1 | AP | Precision | Recall |
| --- | ---: | ---: | ---: | ---: |
| Original LayoutLMv3 | 31.04% | 14.02% | 29.99% | 32.17% |
| LayoutLMv3 + amount recovery | 31.26% | 14.18% | 30.41% | 32.17% |

Recovery raised full-test F1 by **0.22 percentage points**, with higher precision and the same reported recall. This is a follow-up on the previously scored official test. The zero-shot score for the recovery variant remains unrecorded here. The earlier 29.96% zero-shot score applies to the original checkpoint and pipeline.

Run the full export manually from the app repository:

```powershell
.\.venv-data02\Scripts\python.exe -B -m tools.docile_recovery_export `
  --previous-run '.local-runs/layoutlmv3-checkpoint-study/blind-official-test-88f2133e69144e7bb8658983ca907c72'
```

The local export and its provenance are under `.local-runs/layoutlmv3-checkpoint-study/recovery-official-test-ae3ad4864ca743cdb7731f6917487a69/`.

## What the result supports

- **Compared on the same evaluator**, the model had an observed zero-shot F1 lead of 22.79 percentage points. The official result uses a different test population and scoring scope from the local 83-invoice, restricted-label comparison. The local rules score of 34.96% remains the reference for that experiment. [Local results](../local/docile.md#frozen-local-eval-02-comparison)
- **Both exports completed all 1,000 documents.** Rules submitted 2,289 predicted fields and had 819 empty prediction lists. LayoutLMv3 submitted 26,181 predicted fields and had 31 empty lists. These are prediction counts. Per-document gold counts would be needed to attribute the F1 difference to missed fields, extra predictions, or specific layout types.
- **The portal's text-check F1 and AP displayed 0.00% for both submissions.** The export omitted the optional text field, so the text-check scores do not measure the methods' transcription accuracy. The main LIR score uses localization and row membership. [Official prediction format](https://github.com/rossumai/docile#predictions-format-and-running-evaluation)
- **The portal exposed aggregate F1 and AP.** We did not obtain paired per-invoice counts, so precision, recall, and a paired confidence interval are unavailable for this comparison.

The original prediction JSONs and both recorded portal summaries are under `.local-runs/layoutlmv3-checkpoint-study/blind-official-test-88f2133e69144e7bb8658983ca907c72/`. The baseline's private portal entry was removed after its scores were recorded to free the single private LIR slot. The downloaded baseline JSON was verified as the original prediction file.
