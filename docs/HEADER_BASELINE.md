# BASE-01 OCR rules for invoice headers

[Stage index](progress/README.md) | [Project README](../README.md)

BASE-01 applies keyword and position rules to the cached DocILE OCR used in the LayoutLMv3 pilot. It emits DATA-03 extraction records for six header fields. Each prediction retains the printed value, a zero-based page index, and a relative bounding box derived from the source OCR words. [Extraction contract](../contracts/README.md)

The rules prefer explicit labels and look for nearby values on the same line, to the right, or directly below. They use weaker positional cues for some dates, totals, and supplier names. Gross total and amount due have separate rules. When the amount due carries a printed currency mark, the baseline can return that mark as raw text. A printed dollar sign stays `# BASE-01 OCR rules for invoice headers

[Stage index](progress/README.md) | [Project README](../README.md)

BASE-01 applies keyword and position rules to the cached DocILE OCR used in the LayoutLMv3 pilot. It emits DATA-03 extraction records for six header fields. Each prediction retains the printed value, a zero-based page index, and a relative bounding box derived from the source OCR words. [Extraction contract](../contracts/README.md)

The rules prefer explicit labels and look for nearby values on the same line, to the right, or directly below. They use weaker positional cues for some dates, totals, and supplier names. Gross total and amount due have separate rules. When the amount due carries a printed currency mark, the baseline can return that mark as raw text. A printed dollar sign . Resolving it to a currency code belongs to the review normaliser.

## Run the fitting pilot

From the repository root in PowerShell, use the contract environment with the locked dependencies and the prepared private DocILE fitting pilot. [Contract setup](progress/DATA-03.md#prerequisites-and-setup) · [Pilot preparation](DATA_PILOT.md#files-and-reproduction)

```powershell
.\.venv-contracts\Scripts\python.exe -m research.baseline.run_header_baseline
.\.venv-contracts\Scripts\python.exe -m unittest discover -s tests -p test_header_baseline.py -v
```

The first command checks the pilot IDs against the fitting and reserved manifests and processes cached OCR without loading the annotations. It writes `summary.json` and one validated JSON extraction per invoice into a new Git-ignored directory under `.local-runs/base01/`. The second command uses fictional inputs. The baseline run requires no model weights or live OCR.

## Recorded fitting run

The run produced 12 contract-valid records over 16 pages. Eleven invoices had at least one prediction. The remaining invoice received the contract's `NO_FIELDS_FOUND` warning.

| Field | Documents with a prediction |
| --- | ---: |
| Invoice number | 9 |
| Supplier name | 6 |
| Issue date | 8 |
| Gross total | 3 |
| Amount due | 4 |
| Currency mark or code | 3 |

These counts report where the rules emitted a prediction. Header accuracy will be measured using the DATA-05 scoring protocol. BASE-02 adds line-item grouping and reproducible development-set scoring.
