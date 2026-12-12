# MODEL-03 LayoutLMv3 inference with overlapping windows

[Stage index](progress/README.md) | [Project README](../README.md)

MODEL-03 runs the saved LayoutLMv3 checkpoint over every OCR page in a tuning invoice. It renders each nonempty page once, tokenizes its OCR with the original word boxes, and evaluates the text in overlapping windows. Pages without OCR words appear in the coverage trace with zero windows. The runner checks that the PDF and OCR page counts agree. [Checkpoint setup](MODEL_FINE_TUNING.md) · [Frozen splits](progress/DATA-04.md)

Each window has at most 512 model tokens. This allows 510 content tokens and two special tokens. Adjacent windows share 64 content tokens by default. A boundary may fall within a word's subwords. The decoder uses the word's first subword from the window where it has the most context on both sides. An equal margin goes to the earlier window.

The decoder rebuilds spans in original page order and records the windows used for the words in each span. The page index and bounding box come from the original OCR. Existing page-local row grouping applies after decoding. MODEL-04 addresses cross-page reconciliation and evaluates boundary omissions, duplicate predictions, and false merges.

## Run the tuning check

From the repository root in PowerShell, use the DATA-02 environment and select a saved MODEL-02 run:

```powershell
$run = '.local-runs/model02/<checkpoint-run-directory>'
.\.venv-data02\Scripts\python.exe -m research.model.predict_windowed --run-dir $run --owner-only
.\.venv-data05\Scripts\python.exe -m unittest discover -s tests -p test_layoutlmv3_windows.py -v
```

The default sample selects a short single-page invoice, a longer single-page invoice, and a multi-page invoice from the tuning split using OCR only. To run specific tuning invoices, repeat the `--document-id` option. The runner checks every supplied ID against the tuning manifest before opening its PDF or OCR.

The recorded MODEL-03 run published in `.local-runs/model03/`. The current runner publishes new comparisons in `.local-runs/model04/`, with contract-validated records in `extractions/`, per-page coverage in `windows/`, and aggregate counts in `summary.json`. Trace offsets are zero-based within the page's content tokens, with the stop offset exclusive. `word_owners` stores the local window index for each OCR word. [MODEL-04 comparison guide](MODEL_RECONCILIATION.md)

## Recorded check

| Development invoice | Pages | OCR words | Longest page before windowing | Windows |
| --- | ---: | ---: | ---: | ---: |
| Short single-page | 1 | 113 | 244 tokens | 1 |
| Long single-page | 1 | 251 | 627 tokens | 2 |
| Multi-page | 2 | 412 | 918 tokens | 3 |

All 776 OCR words had a window owner. All three extraction records passed the contract, and 145 predicted field spans matched their saved OCR text, box, and window provenance. Short-page predictions matched MODEL-02 exactly. A fictional spanning-field test verifies that a field crossing the ownership boundary retains both window IDs.
