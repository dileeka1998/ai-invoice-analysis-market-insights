# Supervisor demo 2 · Invoice line item recognition

**[Open the offline demo](index.html)** by double-clicking `index.html` in File Explorer. A fresh checkout shows interactive aggregate scores, a fictional row exercise and prediction counts. The RRC and publication links need internet access. No login, model download or submission is required for the demonstration.

**Local research copy only.** The prediction maps use `live-data.js` beside the page. Links under `predictions/` and `evidence/` and the verification commands require the private files. In a checkout, use **Prediction summary** during the two inspection steps and the handbook’s evidence tables in place of the private records.

[Printable handbook](handbook.html) · [Research guide](RESEARCH-GUIDE.md) · [Evidence and methods](EVIDENCE.md) · [Portal screenshot](evidence/02-ensemble/portal-140390.png) · [File checksums](evidence/checksums.sha256)

## The 30-second answer

> On layouts with no labelled training or validation examples, our OCR and rules pipeline scored 7.17% line item F1. Our historical 600-update LayoutLMv3 pipeline scored 29.96% with the same four output categories. A separate ensemble using two frozen organizer models scored 65.73% across a broader field set. Its full blind test F1 was 72.16%. The ensemble changes several parts of the pipeline, so we cannot attribute the whole difference to fine-tuning.

For a rounded headline say **7%, 30% and 66% on unseen layouts**. If the supervisor asks about 73%, explain that **73.41% was the earlier ensemble control on validation**. Its test file is included but has no recorded portal score. The 600-update result is useful for this project’s history. Its Microsoft pretraining is excluded under DocILE’s benchmark rules.

## Choose one row before comparing

| RRC test group | OCR + rules | LayoutLMv3, 600 updates | Final ensemble |
| --- | ---: | ---: | ---: |
| **Zero-shot F1** | **7.17%** | **29.96%** | **65.73%** |
| Full test F1 | 11.30% | 31.04% | 72.16% |
| Few-shot F1 | 5.33% | 30.37% | 57.48% |
| Many-shot F1 | 14.25% | 31.72% | 78.14% |
| Distinct field types emitted over the full test | 4 | 4 | 17 |

These are micro-F1 scores for localizing and grouping line item fields. The percentages cannot tell us how many invoices were perfect. The first two columns are the matched prediction-scope comparison. The third is the broader system result.

## Five-minute live walkthrough

| Time | What to show | What to say |
| --- | --- | --- |
| 0:00–0:45 | **How it works** → fictional invoice | OCR reads “9.00” and its location. Extraction assigns it to the notebook row as its amount. Swap the amounts to show why correct words alone are insufficient. |
| 0:45–1:30 | Three method cards | The rules read aligned headings. Our first trained model learns word labels using page layout. The final system uses frozen organizer models and agreement at prediction time. |
| 1:30–2:15 | **Results** → Zero-shot, then Full test | Read one row at a time. The four-field model gained 22.79 percentage points on unseen layouts. Mention external pretraining and the ensemble’s broader output scope. |
| 2:15–3:15 | **Inspect predictions** → All three · 008 | The first page has 4, 17 and 10 fields respectively. More predictions can include more mistakes. Hover over a box to see its field type and predicted row. |
| 3:15–4:00 | **Date split · 035** → toggle SPOTS and priced | The control has 62 fields across two pages. The final variant has 71. It separates nine pairs of dates. The display filter restricts visible categories only. It never rescores the test. |
| 4:00–5:00 | **Evidence** → portal screenshot, records, verification | Show evidence for each score, run the local check below, then explain the limits of hidden test labels, text accuracy and timing. |

008 and 035 are one-based positions after sorting the same 1,000 document IDs. They were selected to illustrate behavior. We do not know their individual test grades or official shot groups. The diagrams use rounded coordinates in a common page frame. They are a replay of saved outputs, with no PDF images, transcription text or fresh model inference.

## Which JSON goes with which result?

| Folder and prediction file | Use during the meeting |
| --- | --- |
| [01 · rules-lir.json](predictions/01-ocr-rules/rules-lir.json) | Historical reference. 2,289 fields. The private entry was removed after recording the result. |
| [02 · layoutlmv3-lir.json](predictions/02-layoutlmv3-600/layoutlmv3-lir.json) | Original 600-update model. 26,181 fields. The 31.26% follow-up used another pipeline. |
| [03 · ensemble-spots-lir.json](predictions/03-ensemble-spots/ensemble-spots-lir.json) | Control with SPOTS splitting. 21,675 fields. No test F1 recorded. |
| [04 · ensemble-priced-lir.json](predictions/04-ensemble-priced/ensemble-priced-lir.json) | Final candidate with guarded date splitting. 21,744 fields. Matches the described method for the recorded 72.16% full and 65.73% zero-shot result. |

The portal method description identifies the correction. Its submitted bytes have not been independently retrieved for comparison with 04. The verifier matches **each local copy** to its frozen local export. Avoid re-uploading a file, deleting an entry or changing visibility for this demonstration.

## Live verification

Open PowerShell at the project repository root. The first command only reads the package and uses standard Python. The second checks the local dataset archives as well. The last independently scores the saved validation predictions using the local DocILE environment. Run one command at a time.

```powershell
$demo = ".\docs\demo\supervisor-demo-2"
Invoke-Item "$demo\index.html"
python -B "$demo\verify_demo.py"
```

```powershell
.\.venv-data05\Scripts\python.exe -B "$demo\verify_demo.py" --archives
.\.venv-data05\Scripts\python.exe -B "$demo\verify_demo.py" --score-validation
```

The archive check should show 5,180 train, 500 validation and 1,000 test IDs with no intersections. The validation replay should show **7,694 TP, 1,972 FP, 2,949 FN and 75.7694% F1**. The server holds the blind test labels. A local checksum confirms file identity and cannot recreate an official test score.

**Private handling.** Keep this folder local. The prediction and evidence folders and viewer data are excluded from Git. Copy the whole directory locally for a backup. A Git checkout alone will omit private assets. The private ensemble page displayed an expiry of **16 January 2027**. Retain the included screenshot and score records under the applicable research and data-use permissions.
