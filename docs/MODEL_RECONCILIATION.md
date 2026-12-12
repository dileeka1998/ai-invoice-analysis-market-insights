# MODEL-04 Reconciliation of windowed invoice predictions

[Stage index](progress/README.md) | [MODEL-03 windowed inference](MODEL_WINDOWED_INFERENCE.md)

MODEL-04 adds three conservative reconciliation rules to the windowed LayoutLMv3 inference path.

- At a window boundary, the previous window can recover a missed word in a vendor name or line-item description. Both words must be close on the same OCR line. The previous window must predict Inside with probability at least 0.65 and exceed the owning window's Outside score. Existing Begin predictions are preserved.
- Exact duplicates use the field type, page, and original OCR word boxes and text as their identity. The surviving span retains the highest score and all contributing window IDs. Repeated descriptions at other locations remain separate.
- Adjacent tail and head rows can join across a page break when the descriptions align horizontally, the first ends in a continuation mark, the second starts in lowercase, and numeric field types are complementary. The joined row retains each field's original page, box, and text. Competing numeric fields or identical descriptions keep the rows separate.

## Run a comparison

From the repository root in PowerShell, use a saved MODEL-02 checkpoint run and the DATA-02 environment. [Checkpoint setup](MODEL_FINE_TUNING.md)

```powershell
$run = '.local-runs/model02/<checkpoint-run-directory>'
.\.venv-data02\Scripts\python.exe -m research.model.predict_windowed --run-dir $run --owner-only
.\.venv-data02\Scripts\python.exe -m research.model.predict_windowed --run-dir $run
.\.venv-data05\Scripts\python.exe -m unittest discover -s tests -p test_layoutlmv3_reconcile.py -v
```

Both modes use the same default tuning sample. To choose other tuning invoices, repeat `--document-id` with the same values for both commands. Outputs go to unique directories under `.local-runs/model04/`. Each page trace records recovered words and the alternate window that supplied them. Each run summary counts duplicate spans removed and cross-page rows emitted.

## Development results

The first paired check used four single-page invoices above the token limit and four multi-page invoices. It used the same checkpoint, 64-token overlap, and tuning IDs in both modes. Both generated eight valid records and preserved 94 pairs of rows with repeated predicted descriptions. The sample contained zero selected gold fields spanning a window boundary and zero selected gold rows spanning a page break.

| Task | Invoices scored | MODEL-03 micro-F1 | MODEL-04 micro-F1 |
| --- | ---: | ---: | ---: |
| KILE headers | 8 | 25.87% | 25.87% |
| LIR line items | 7 | 46.40% | 46.40% |

A second check selected two tuning invoices with annotated descriptions spanning window ownership boundaries. Both modes missed all four of those descriptions and produced identical predictions. Two of the missed descriptions had words on the same OCR line at the ownership boundary. None triggered the alternate-window confidence rule. The tuning scan found no annotated cross-page row in the selected field set.

The fictional regressions cover recovery of an omitted word, removal of an exact duplicate, a cross-page continuation, and rejection of false merges. The observed tuning results leave boundary recovery as an open issue and cross-page row joining verified with fictional data only.

The [boundary troubleshooting notes](MODEL_BOUNDARY_TROUBLESHOOTING.md) record the overlap replay, the BIO decoder diagnosis, and the rejected geometry candidate.
