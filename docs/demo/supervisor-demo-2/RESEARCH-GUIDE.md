# Research guide · Extracting invoice line items

[Start the demo](index.html) · [Five-minute walkthrough](README.md) · [Evidence, sources and checks](EVIDENCE.md)

## 1. The question and the unit of analysis

**To what extent does a layout-aware deep-learning approach improve invoice field and line-item extraction across varied layouts compared with an OCR/rule-based baseline, and what processing-efficiency trade-offs arise?**

An invoice has information about the whole document and information repeated for each purchase. A document number or an amount due is a header field. A description, quantity, unit price and row amount belong together as a line item. In DocILE, Key Information Localization and Extraction (KILE, Task 1) covers document fields. Line Item Recognition (LIR, Task 2) also requires grouping fields into rows. The four prediction files in this package address **Task 2**. They do not settle every part of the research question.

| Question | Evidence we can defend | Remaining work |
| --- | --- | --- |
| RQ1. How accurate is extraction across layouts? | Blind-test LIR F1 and average precision for each layout group. The ensemble reached 65.73% F1 on zero-shot layouts and 78.14% on many-shot layouts. | Evaluate final header extraction separately. Study errors on labelled documents from the target business population. |
| RQ2. How does it compare with rules? | Two historical systems predicted the same four types. Compare the wider ensemble separately. Local labelled studies supply precision, recall and some exact-text measurements. | Score all three on identical fields, documents, labels and text conventions. Report missing values explicitly. |
| RQ3. What does it cost? | The two original exports have timing records. A separate controlled study measured latency and memory. | Measure both ensemble model passes, OCR, preprocessing, post-processing and memory together on the same hardware. |

## 2. What traditional OCR does

**Optical character recognition** detects text on a page and recognizes characters. A typical engine returns words, confidence estimates and rectangles around the words. In everyday use this can include image cleanup, text detection, line segmentation and recognition. Modern OCR engines can themselves use neural networks. Here “traditional OCR + rules” describes the **decision logic after OCR**.

For example, take this fictional invoice.

```text
DESCRIPTION       QTY    UNIT PRICE    AMOUNT
Notebook           2          4.50      9.00
Folder             1          6.00      6.00
```

OCR can find two occurrences of “6.00”. The left occurrence is a unit price. The right occurrence is the amount for the folder row. The same string can have different roles and locations. A system can transcribe both perfectly and still fail LIR if it switches their labels or rows.

The DocILE runs used **the benchmark's cached OCR**. The separate application upload demo uses Tesseract and has additional recovery options. Quoting the blind-test results as a Tesseract accuracy measurement would misdescribe this experiment. The trained models add information and computation beyond the shared OCR source. In particular, LayoutLMv3 reads page images. Some stages use boxes snapped to the printed text.

## 3. Method 01 · Why OCR + rules is our baseline

A baseline is a fixed reference procedure against which we measure the benefit and cost of a change. We chose a heading-and-column parser because invoice tables often repeat a small set of visual conventions. It requires no task-specific optimization, can run on a CPU and produces decisions that a reviewer can trace back to headings and word boxes.

1. Sort OCR words into visual lines using vertical centers and word heights. Sort each line from left to right.
2. Match heading phrases such as “quantity” or “unit price” and estimate column boundaries. Reject weak header candidates.
3. Assign words to cells, look for a valid numeric quantity, and keep a nearby wrapped description when the geometry supports it. Stop at totals or large gaps.
4. Emit each recognized field with its page, box, type and row ID. The chosen types are **description, quantity, gross unit price and gross amount**. Explicit net and tax columns are excluded. An ambiguous price heading can still be mistaken for a gross price.

**Why the comparison is useful.** The original pair used the same official test IDs, cached OCR source, four submitted types, text omission and evaluator. The extractor has explicit implementation rules, development tests and a frozen configuration. All 1,000 attempts completed, including documents with empty predictions. Removing difficult empty cases would distort the comparison.

**Why the score is low.** The rules returned no LIR predictions on 819 of 1,000 documents. Unfamiliar headings, continuation pages and misaligned columns can prevent table detection. On a separate 490-document eligible tuning set, precision was about 49.2% and recall about 5.2%. That pattern supports a coverage problem. We cannot infer how many blind-test empty documents contained target fields. The 7.17% zero-shot F1 characterizes this specific parser and field scope. It is not a universal OCR performance figure or a limit on commercial products.

## 4. Method 02 · Fine-tuning LayoutLMv3

LayoutLMv3 is a pretrained document transformer. It uses text, two-dimensional word positions and visual page information to learn context. A number below “QTY” and the same number beside “Invoice No.” can therefore receive different labels. **Fine-tuning** updates model parameters using examples with known answers. An optimizer update is one parameter adjustment. An epoch is a pass over an entire training set.

The project initialized a Microsoft LayoutLMv3 base model and trained field-specific tags for six header and four line-item types. The first word of a field receives a Begin tag, continuing words receive Inside, and unrelated words receive Outside. At inference the pipeline joins words into spans, reconciles overlapping windows, removes duplicate predictions and groups fields into rows. Only the four line-item types went into this Task 2 file.

| Training or selection choice | Recorded configuration |
| --- | --- |
| Optimization | CPU, AdamW, batch size 1, learning rate 0.00005, gradient clipping 1.0, seed 20261208 |
| Fitting | Eligible single-page fitting invoices within the token limit. The selected run completed 600 updates in about 30.4 minutes. |
| Inference | Maximum 512 tokens per window with 64-token overlap. The selected LIR cutoff was 0.0. |
| Selection | Compare the same 527 local tuning documents, of which 490 had relevant LIR gold fields. Maximize development LIR micro-F1, breaking ties in favor of fewer updates. |

| Updates | Local tuning precision | Recall | F1 |
| ---: | ---: | ---: | ---: |
| 300 | 23.47% | 42.88% | 30.34% |
| **600** | **30.23%** | **62.45%** | **40.74%** |
| 1,200 | 25.61% | 63.82% | 36.55% |

More training increased recall slightly at 1,200 updates but introduced enough extra predictions to lower F1. This was the reason for selecting 600 updates before the blind export. The recorded full-test and zero-shot scores for this version were 31.04% and 29.96%. A later amount-recovery experiment scored 31.26% overall and is excluded from this comparison.

**Important eligibility finding.** The [saved selection](evidence/01-original/candidate-600.json) identifies `microsoft/layoutlmv3-base`. Its external document pretraining used IIT-CDIP, which [the DocILE paper explicitly excludes in Table 3](https://arxiv.org/pdf/2302.05658#page=14). The [benchmark rules](https://docile.rossum.ai/static/docile_rules_and_prize_eligibility.pdf) prohibit models trained on external document datasets. The score records what RRC returned. Label it **historical research result, excluded pretraining**, and avoid claiming a compliant leaderboard result. A possible pretraining-source overlap cannot be ruled out by checking the DocILE split IDs. No specific duplicated invoice is established by this fact.

The project also records a separate controlled 300-update experiment using organizer DocILE-only initializations. On the full test the unsupervised and synthetic-pretrained pipelines scored 15.25% and 25.73%. These [separate runs](../../DOCILE_SYNTHETIC_PRETRAINING.md) provide context for pretraining. Their zero-shot figures are unrecorded in this demo. A clean follow-up would repeat the same four-field selection and evaluation using eligible weights throughout.

## 5. Method 03 · Confidence-aware prediction-level ensemble

This method uses the organizers’ final RoBERTa-base and LayoutLMv3 checkpoints with synthetic pretraining. The saved directories end in **316500** and **315750** respectively. Those suffixes identify releases. The project did not train those models for that many updates. The organizer LayoutLMv3 starts from the DocILE-pretrained model and is different from our 600-update checkpoint.

**Why combine them?** On the 500 validation documents RoBERTa was the stronger single extractor. The models made partly different errors. Agreement offered a way to rescue uncertain predictions while discarding some spurious ones. Both models remain frozen. No RoBERTa outputs were used to update LayoutLMv3 weights.

1. RoBERTa supplies field candidates and line-item IDs. Its DocILE implementation uses text and spatial features. LayoutLMv3 supplies a second prediction set from text, spatial and visual information.
2. Apply guarded description joins and remove likely schedule dates below invoice totals. The date rule looks for a repeated date/time pattern and protects pages with priced lines. It does not simply delete dates.
3. Keep each cleaned RoBERTa field with score at least 0.99. If the score is lower, keep the field only when LayoutLMv3 agrees on type, page and the same nonempty set of OCR character centers. The model score is a decision threshold, with no guarantee of 99% correctness.
4. In both file 03 and file 04, separate an integer and a SPOTS suffix into quantity and unit fields, estimating the boundary by character count. This is a narrow adaptation of the [USTC-iFLYTEK post-processing rule](https://github.com/SPRATeam-USTC/DocILE-Competition/blob/main/LIR/post_process/process_result_new.py#L154-L179).
5. Only in file 04, split two stacked dates when two distinct OCR words account for the full predicted region and the same row has a unit price and an amount. Preserve the row and page. The system never selects a rule by test layout ID.

**Example.** A field with score 0.97 would disappear under confidence filtering alone. It survives if both models place a quantity over the same OCR characters on the same page. An overlapping prediction labelled as a unit price does not count as agreement. LayoutLMv3 alone cannot introduce an unrelated new candidate.

### Which changes helped?

| Validation experiment | All 500 F1 | Local unseen 124 F1 |
| --- | ---: | ---: |
| Raw RoBERTa | 70.12% | 46.47% |
| Confidence only, same final corrections | 74.07% | 47.96% |
| All cleaned RoBERTa fields, same final corrections | 74.57% | 48.10% |
| Ensemble without SPOTS or date splitting | 71.73% | 49.80% |
| Ensemble with SPOTS, file 03 recipe | 73.41% | 49.80% |
| **Ensemble with SPOTS and guarded date splitting, file 04 recipe** | **75.77%** | **49.80%** |

Holding the 0.99 cutoff and final corrections fixed, adding the agreement exception gave **+1.70 percentage points overall and +1.84 on the local unseen group**. The unseen paired 95% layout bootstrap interval was +0.68 to +3.25 points across 10,000 resamples. These are exploratory estimates after repeated use of validation data. The portal test pair changes the date rule only. It cannot isolate the official impact of LayoutLMv3 agreement.

All 113 SPOTS splits came from 16 validation documents in familiar layout 930. All 149 guarded date splits came from 17 documents in that same layout. Excluding layout 930 left both date variants at 73.63%. The blind test files differ in just ten documents and 69 date fields. Whether those fields improved blind F1 is unknown without a separate score for file 03.

### What did we reject?

A broader unit vocabulary split 28 quantities that should have remained intact and reduced validation F1 from 73.41% to 73.03%. A learned row classifier yielded 73.33%. The weekday extension lifted the local unseen result to 50.33%, concentrated in three documents from one layout, and reduced overall F1 to 73.35%. These were excluded. A previous targeted fine-tuning trial also missed its development criteria. Report these outcomes to show how the final decisions were made.

## 6. What to conclude

The comparison supports a practical benefit from layout-aware extraction on this blind test. The strongest result belongs to the complete ensemble. The four-field comparison measures a change of pipeline, including access to images, external pretraining and the grouping implementation. A causal claim about fine-tuning alone would require a matched control with the same architecture, permitted initialization, fields and post-processing. Different output scopes and the historical pretraining restriction limit any numerical three-way ranking.

The research still needs matched text, header and end-to-end cost measurements. A sensible next experiment would score all three systems on fresh labelled invoices under one four-field protocol, preserving text and timing each stage. Retain a separate broader LIR result for the system’s actual coverage. Use any new blind evaluation only under the benchmark rules.
