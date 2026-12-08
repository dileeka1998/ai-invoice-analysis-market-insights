# MODEL-01 LayoutLMv3 invoice labels and extraction records

[Stage index](progress/README.md) | [Project README](../README.md)

MODEL-01 connects the six header and four line-item labels from DATA-05 to a LayoutLMv3 encoder. One classifier per field predicts whether a word is outside a span, begins it, or continues it. This allows the same OCR word to carry more than one field label when their locations overlap. [Scoring protocol](EVALUATION_PROTOCOL.md) · [Shared field lists](../research/data/invoice_labels.py)

A training word matches an annotation when at least half its box lies inside that annotation. Among competing annotations of the same type, the rule prefers greater word overlap, then the smaller annotation box. The label applies to the first tokenizer subword. Special tokens and further subwords are ignored by the loss. The runner verifies that the tokenizer preserves the corresponding OCR boxes.

The decoder reconstructs text from contiguous OCR words and uses the union of their original boxes. It groups line-item spans by page and vertical alignment using the first word in each span. Line-item IDs are unique across the document. Repeated text on separate visual rows stays separate. This geometric grouping can split wrapped rows or merge nearby parallel columns. Cross-page grouping and overlapping windows remain later stages. [Prediction decoder](../research/model/layoutlmv3_output.py) · [Extraction contract](../contracts/README.md)

## Run the fitting-page check

From the repository root in PowerShell, use the prepared fitting pilot and the existing DATA-02 environment. The recorded run used Python 3.14, CPU PyTorch 2.10.0, Transformers 4.57.6, PyMuPDF 1.27.2.2, and Pillow 12.1.1. [Pilot preparation](DATA_PILOT.md#files-and-reproduction)

If the DATA-02 environment is absent, create it and install those dependencies:

```powershell
py -3.14 -m venv .venv-data02
.\.venv-data02\Scripts\python.exe -m pip install torch==2.10.0 --index-url https://download.pytorch.org/whl/cpu
.\.venv-data02\Scripts\python.exe -m pip install transformers==4.57.6 PyMuPDF==1.27.2.2 Pillow==12.1.1 -r requirements-contracts.lock
```

Put `config.json`, `preprocessor_config.json`, `tokenizer_config.json`, `vocab.json`, `merges.txt`, and `model.safetensors` from the pinned checkpoint in `.local-models/cfbbbff0762e6aab37086fdd4739ad14fe7d5db4/`. The pilot loads the checkpoint and tokenizer locally. [Pinned Microsoft checkpoint](https://huggingface.co/microsoft/layoutlmv3-base/tree/cfbbbff0762e6aab37086fdd4739ad14fe7d5db4)

```powershell
.\.venv-data02\Scripts\python.exe -m research.model.run_invoice_model_pilot
.\.venv-data02\Scripts\python.exe -m unittest discover -s tests -p test_layoutlmv3_invoice.py -v
```

The pilot checks split membership, selects a complete single-page fitting invoice within the 512-token budget, runs one CPU training update, and decodes predictions on the same page. It writes `summary.json` and `extraction.json` in a new Git-ignored directory under `.local-runs/model01/`. The four focused tests use fictional OCR and run without model weights.

## Recorded results

| Check | Observed |
| --- | ---: |
| OCR words and text tokens on the selected page | 106 words, 202 tokens |
| Target annotations aligned on that page | 15 of 15 across eight field types |
| Field types with alignment across the 13 fitting-pilot pages within the token budget | 10 of 10 |
| Model output shape | 1 × 202 × 10 × 3 |
| CPU training update | 3.82 s on four threads, finite loss of 1.1572 |
| Model output checked against source OCR | 378 exact text and box spans across the header and 26 predicted rows |

The output after one update is a structural check using the same fitting invoice. The classifier is newly initialised, and the output contains many noisy predictions. MODEL-02 fine-tunes the model and measures performance on tuning data. MODEL-03 adds windowing for pages that exceed the token limit. No reserved evaluation invoices were used.
