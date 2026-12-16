# Evidence, scoring and questions a supervisor may ask

[Walkthrough](README.md) · [Methods](RESEARCH-GUIDE.md) · [Offline results](index.html#results) · [Prediction maps](index.html#viewer)

## How trustworthy is DocILE?

DocILE is the Document Information Localization and Extraction benchmark used at ICDAR and CLEF 2023. The [dataset paper, sections 3.1–3.5](https://arxiv.org/pdf/2302.05658#page=6) describes its construction. It includes business documents from the UCSF Industry Documents Library and US broadcast Public Inspection Files. The labelled sample is about 46.3% UCSF and 53.7% PIF. It contains varied document styles and business forms, including invoices and orders. Calling every test item a typical retail invoice would overstate representativeness.

**What was checked by people?** Human annotation covers page, box, type and text, plus row IDs for LIR. The paper reports roughly 2,500 hours including verification for 6,680 documents. Annotation guidelines resolve issues such as duplicate tables. A field may span lines or part of a word. Annotation mistakes, OCR errors and ambiguous layouts remain possible. We have no measured “dataset accuracy percentage.” A documented process and an independent evaluator support trust without guaranteeing error-free labels.

**What was checked here?** We read the local split indexes and verified 5,180 training, 500 validation and 1,000 test document IDs, with zero pairwise ID intersections. Both ZIP fingerprints match the run records. Every test ID has a PDF, cached OCR and a metadata-only annotation file. Every copied prediction file has exactly that ID set. These checks catch missing or mixed inputs. They cannot rule out all visually similar pages, prior exposure through other corpora or mistakes in annotations. The test PDF and OCR files remain outside this package.

**Why more than one split?** Training supplies examples to fit models. Validation supports selection and error analysis. Repeated decisions on it create optimism. Test annotation fields are withheld and scored by the [RRC evaluator](https://rrc.cvc.uab.es/?ch=26&com=tasks). Earlier portal submissions exposed aggregate scores. The test labels remained hidden, but earlier scores may have influenced later research decisions.

| Population | What defines it | What it answers |
| --- | --- | --- |
| Official full test | All 1,000 test documents | Pooled field and row performance across layouts |
| Official zero-shot | No labelled train or validation documents in the test layout cluster | Transfer to unseen layout families |
| Official few-shot | One to three labelled examples in that cluster | Performance with limited layout exposure |
| Official many-shot | Four or more such examples | Performance on familiar layouts |
| Local validation | 500 labelled documents. 124 across 60 layouts were absent from training. | Reproducible local experiments, including a 49.80% result on those 124 |
| Local strict subset | 108 of those 124 across 53 layouts after excluding linked training and reviewed components | Sensitivity analysis, 46.92% final ensemble F1 |
| Project tuning | 527 local tuning documents, including 490 eligible for four-field LIR | Selecting the historical training budget |
| Earlier reserved study | 91 unseen-layout documents, including 83 eligible for four-field LIR | Local paired estimates with restricted labels |

A shot is a labelled example of a layout family. It does not count examples of a particular word or the model’s total training set size. See [DocILE competition overview, sections 3 and 5](https://ceur-ws.org/Vol-3497/paper-049.pdf) and [the local strict-cohort definition](../../DOCILE_MATCHED_EXPOSURE.md). A few-shot group can score below zero-shot because the groups contain different documents, layouts and field distributions. These group averages alone cannot establish the cause.

## What exactly counts as correct?

A JSON file maps each test document ID to a list of predicted fields. An empty list keeps the document in the evaluation. A fictional record illustrates the format.

```json
{
  "example-document": [
    {
      "fieldtype": "line_item_quantity",
      "page": 0,
      "bbox": [0.42, 0.31, 0.46, 0.34],
      "line_item_id": 2,
      "score": 0.996,
      "use_only_for_ap": false
    }
  ]
}
```

- Page 0 means the first page. The four relative coordinates specify left, top, right and bottom. A predicted score is the model’s confidence signal.
- Line-item IDs group fields. A predicted row numbered 2 can match a reference row numbered 9. The evaluator pairs predicted and reference rows one-to-one to maximize matched fields. Numbers do not have to be identical across files.
- Within matched rows, page and field type must agree. The default evaluator compares the OCR pseudo-character centers covered by each box. It approximates character positions within OCR words. At the default threshold the covered center sets must match. The box coordinates need not be pixel-identical. The code handles intersecting boxes containing no centers as a special case.
- Unmatched predictions are false positives (FP). Missed reference fields are false negatives (FN). Correct, one-to-one matches are true positives (TP). Wrong rows, duplicate fields and extra characters inside a box can all reduce F1.
- Precision = TP / (TP + FP). Recall = TP / (TP + FN). Micro-F1 = 2TP / (2TP + FP + FN). The evaluator adds counts over all relevant fields before dividing. Large tables can have more influence than short ones. Full-test F1 is not the average of the three shot percentages.
- Average precision (AP) summarizes the precision-recall curve as predictions are ranked by confidence. AP is different from precision at a single cutoff. The exports contain no AP-only fields.
- The default LIR score targets location, class and row grouping. Optional transcription text was omitted in these exports. The displayed zero on “Check Text Extractions” is uninformative about OCR or field-value accuracy. Measure text separately using outputs that retain values.

[Prediction specification and scoring](https://github.com/rossumai/docile#predictions-format-and-running-evaluation) · [Field matching code](https://github.com/rossumai/docile/blob/45f1f00d184664e23b0fb657574ce07b2bfac065/docile/evaluation/pcc_field_matching.py) · [Row matching code](https://github.com/rossumai/docile/blob/45f1f00d184664e23b0fb657574ce07b2bfac065/docile/evaluation/line_item_matching.py)

### Recalculate a score in front of the supervisor

For the guarded-date ensemble on **validation**, TP = 7,694, FP = 1,972 and FN = 2,949. The 10,643 reference fields equal TP + FN. Precision is 79.60%, recall 72.29% and F1 is **15,388 / 20,309 = 75.7694%**. The [live verification script](verify_demo.py) can recompute this from the original cached validation predictions and the labelled archive. It does not retrain the model. Portal test counts are unavailable here. Test F1 cannot be recomputed from prediction JSONs alone.

### Why the four-field comparison matters

The portal evaluates the Task 2 label set even if a method predicts fewer categories. The historical four-field files contain description, quantity, gross unit price and gross amount. The final ensemble emits 17 distinct types across this test, including dates, codes and units. Its extra categories change possible recall and introduce new opportunities for false positives.

On the 500 labelled validation documents, 6,336 of 10,643 gold fields belong to the original four types. If a hypothetical method predicted every one of these correctly with no extras, recall would be 59.53% and full-label F1 would be **2 × 6,336 / (6,336 + 10,643) = 74.63%**. This ceiling depends on the validation mix. It is neither the actual four-field score nor a test-set ceiling. Filtering just the prediction JSON is insufficient. A matched restricted evaluation must filter both predictions and reference fields, then redo row matching and metric computation on a common document set.

## Evidence ledger

All percentages below are portal readings. The entries are private or historical. A portal reading alone is not proof of eligibility, peer review or independent replication.

| Test group | Rules F1 | Rules AP | 600 F1 | 600 AP | Final F1 | Final AP |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Full | 11.30 | 4.08 | 31.04 | 14.02 | 72.16 | 59.11 |
| Zero-shot | 7.17 | 2.81 | 29.96 | 12.80 | 65.73 | 53.54 |
| Few-shot | 5.33 | 1.78 | 30.37 | 12.87 | 57.48 | 36.78 |
| Many-shot | 14.25 | 5.25 | 31.72 | 14.97 | 78.14 | 66.47 |

| Claim | Primary evidence in this package | Interpretation |
| --- | --- | --- |
| Rules result, 12 Dec 2026 | [Recorded portal scores](evidence/01-original/rules-official-scores.json) and [original export](evidence/01-original/summary.json) | Entry 140269 was removed after recording. Its earlier download was verified against the submitted file. Reopening the historical URL may fail. |
| LayoutLMv3 result, 12 Dec 2026 | [Scores](evidence/01-original/layoutlmv3-official-scores.json), [selection](evidence/01-original/candidate-600.json), [training record](evidence/01-original/training.json), [method 140270](https://rrc.cvc.uab.es/?ch=26&com=evaluation&view=method_info&task=2&m=140270) | A recorded score from a model with excluded external pretraining. The lock selects the 600-update version. |
| Ensemble result, 16 Dec 2026 | [Screenshot](evidence/02-ensemble/portal-140390.png), [score transcription](evidence/02-ensemble/ensemble-official-scores.json), [method 140390](https://rrc.cvc.uab.es/?ch=26&com=evaluation&view=method_info&task=2&m=140390) | Values were read from the live chart's accessible labels. The screenshot shows bars. It is not the source of rounded visual estimates. The private page displayed expiry on 16 Jan 2027. |
| Prediction identity | [Original summary](evidence/01-original/summary.json), [ensemble summary](evidence/02-ensemble/summary.json), [input lock](evidence/02-ensemble/lock.json), [prior LayoutLMv3 lock](evidence/02-ensemble/layout-input-lock.json), [prior summary](evidence/02-ensemble/layout-input-summary.json) | Copied SHA-256 hashes agree with the original local run records. The final portal method describes the priced correction. We have no independent portal download hash for 04. |
| Development evidence | [Validation ablation](evidence/02-ensemble/full-validation.json) and [date and row experiments](evidence/02-ensemble/boundary-validation.json) | Local RoBERTa inference matched released boxes and row groupings on 498/500 documents. The [organizer LayoutLMv3 reproduction](../../DOCILE_SYNTHETIC_PRETRAINING.md) matched 496/500. Small numerical or grouping differences are possible. |
| Paired controls | [03](predictions/03-ensemble-spots/ensemble-spots-lir.json) and [04](predictions/04-ensemble-priced/ensemble-priced-lir.json) | 21,675 and 21,744 fields. Both left 85 documents empty. Only dates differ. Both have 14,245 predictions in the four common categories. |

**Can we say 58.56 points of improvement?** Subtracting 7.17 from 65.73 gives a descriptive difference between complete systems under one portal metric. Their prediction scopes, trained components and post-processing differ. It does not estimate the effect of fine-tuning. The original four-field pair differs by **22.79 points on zero-shot and 19.74 on the full test**, subject to the pretraining caveat. The official aggregates here do not support a per-document confidence interval or a significance claim.

## Supporting evidence for text, precision, recall and cost

These figures help answer follow-up questions. Each line has its own population and measurement protocol.

| Earlier local four-field study | Rules | LayoutLMv3 · 300 | LayoutLMv3 · 600 replay |
| --- | ---: | ---: | ---: |
| Unseen LIR documents | 83 | 83 | 83 |
| Precision | 63.08% | 26.48% | 27.89% |
| Recall | 24.18% | 47.80% | 51.65% |
| Micro-F1 | 34.96% | 34.08% | 36.22% |
| Exact-text field recoveries out of 728 | 152 | 311 | Not quoted |

The earlier prespecified 300-update comparison gave a difference of −0.87 percentage points before rounding the individual scores, with a paired 95% interval from −17.34 to +20.83. The later 600-update replay gave +1.27 points with a paired interval from −16.72 to +23.92. Both include zero. The reserved study is useful contrary evidence against universal superiority. These are local restricted-label scores. The portal’s zero-shot cohort and label denominator differ. [Local study](../../results/local/docile.md) · [Uncertainty and resource measurements](../../PAIRED_EVALUATION_ANALYSIS.md)

| Measurement | OCR + rules | Layout-aware run | Boundary of measurement |
| --- | ---: | ---: | --- |
| Original blind export loop, 1,000 files | 124.055 s | 1,653.944 s, 600 updates | About 0.124 vs 1.654 s per document, about 13.3×. Includes the export loop using cached OCR. Model creation preceded the timer. |
| Cached OCR extraction p95 | 7.96 ms | 2.287 s, 300 updates | Separate local study. 91 primary invoices, three repetitions per method, one worker, at most four CPU threads. |
| Highest process-tree working-set bound | 48.9 MiB | 1.36 GiB, 300 updates | Conservative memory bound from that same local study. |
| Training | No supervised extractor fitting | 1,825.3 s and about 4.49 GiB peak working set, 600 updates | CPU training log, separate from inference. |
| Final RoBERTa test loop | — | 16 min 20 s | Reported in the 16 Dec console log for 1,000 documents. Excludes earlier LayoutLMv3 inference and subsequent ensemble export. |

**Was the ensemble faster?** We cannot tell from these runs. A fair measurement should run the full pipeline under the same OCR caching policy, machine, thread count, warm-up and document order. Record cold startup, median and p95 latency, peak process-tree RAM, CPU use, elapsed time and throughput. Report live OCR separately. The old timing study and the new component timing cannot be combined into a single measured latency.

## Further reading and local implementation

- [Šimsa et al., DocILE Benchmark for Document Information Localization and Extraction](https://arxiv.org/abs/2302.05658) covers annotation, splitting, evaluation and the restriction in Table 3. [Benchmark and competition rules](https://docile.rossum.ai/static/docile_rules_and_prize_eligibility.pdf) allow training and validation development and prohibit manual test edits and external document pretraining.
- [Huang et al., LayoutLMv3](https://arxiv.org/abs/2204.08387) describes multimodal pretraining. [Organizer baseline releases](https://github.com/rossumai/docile/tree/main/baselines) document different initialization paths. The name of the architecture alone cannot establish which weights were used.
- [USTC-iFLYTEK competition paper](https://ceur-ws.org/Vol-3497/paper-052.pdf) and [their splitting implementation](https://github.com/SPRATeam-USTC/DocILE-Competition/blob/main/LIR/post_process/process_result_new.py#L154-L179) inspired the SPOTS correction. This project did not train GraphDoc.
- Local code for [OCR rules](../../../research/baseline/line_item_rules.py), [field tags](../../../research/model/layoutlmv3_targets.py), [original export](../../../tools/docile_blind_export.py), [ensemble](../../../tools/docile_ensemble_trial.py), [boundary rules](../../../tools/docile_boundary_rows.py) and [blind pairing](../../../tools/docile_ensemble_test_pair.py). These relative links require the project repository.
- [Original portal study](../../results/official-docile/README.md) · [Matched exposure study](../../DOCILE_MATCHED_EXPOSURE.md) · [Ensemble protocol](../../DOCILE_ENSEMBLE_TEST_PAIR.md) · [Dates and rows](../../DOCILE_BOUNDARY_ROWS.md). Local Markdown files are supplementary research notes.
