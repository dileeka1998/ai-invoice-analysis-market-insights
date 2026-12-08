# Initial DocILE pilot

Recorded: 9 November 2026. This is a training-data feasibility profile, not a model result. No model has been trained, and no extraction score is claimed.

## Observed archive and training data

| Item | Observed count |
| --- | ---: |
| Released training documents | 5,180 |
| Released validation IDs reserved during preparation | 500 |
| Validation annotation files opened during preparation | 0 |
| English tax invoices in released training | 3,512 |
| Tax invoices with line-item annotations | 3,278 |
| Provisional invoice fitting documents | 2,985 |
| Provisional invoice tuning documents | 527 |
| Pilot invoices selected from fitting portion | 12 |

The 500 reserved IDs cover the released business-document validation split. DATA-04 applies the same English tax invoice rule to that split before final scoring.

The released training collection also contains orders, purchase orders, receipts, proformas, utility bills, sales orders, credit notes and debit notes. Initial eligibility is explicitly `document_type == tax_invoice` and `language == eng`. Do not train on every released training document by default.

All 5,180 released training documents are labelled English in their metadata. They have one to three pages. The selected pilot includes nine one-page, two two-page and one three-page invoice. All 12 source PDF page counts match their annotations and have extracted OCR and annotation files.

## Split procedure

The preparation script uses seed 20261109 and a deterministic group order. Documents with a shared layout ID or shared (source, original filename) are linked into connected components. Entire components go into either fitting or tuning; the target tuning proportion is 15%, achieved here with 527 documents. This also handles transitive links between layouts and original files.

The pilot is a subset of fitting data and is disjoint from tuning and all reserved validation IDs. Preparation extracted only pilot resources and left the original archive intact.

The initial DATA-04 audit matched the provisional manifests to the archive's released split lists and confirmed that no connected layout or source-file group spans fitting and tuning. It found zero byte-identical PDF groups across all 5,680 released PDFs using SHA-256. This initial check opened zero reserved annotations.

Run the read-only audit from the repository root:

```powershell
py -m research.data.audit_docile_splits
```

The audit prints aggregate counts for manifest membership, layout and source-file overlap within the eligible training population, and exact PDF duplicates across the release.

### Evaluation subset policy

- A reserved invoice is eligible when its metadata has `document_type == tax_invoice` and `language == eng`. The audit reads the reserved annotation files because DocILE stores this metadata alongside field labels. It uses only layout, source, eligibility and page-count metadata from those files. It does not use field labels or run an extractor or scorer.
- A reserved invoice has a familiar layout when its layout ID or original source file links it, directly or transitively, to the fitting or tuning set. The primary subset requires a known layout ID with no such link. The secondary subset contains familiar layouts. Both subsets exclude duplicate candidates.
- The duplicate screen compares eligible reserved invoices and all fitting and tuning invoices. It hashes ordered grayscale page renders at 72 DPI. It also flags a pair when its normalized OCR transcripts match with at least 50 alphanumeric characters and every corresponding page's 128-bit difference hash differs by at most four bits. The OCR rule can miss copies with recognition or content changes, and visual fingerprints can change with crops or rotation.
- Reserved duplicate candidates are quarantined. A fitting/tuning visual duplicate or a cross-split exact PDF duplicate requires review before publication of frozen manifests.

Run the full evaluation audit with the DATA-02 Python environment, which provides PyMuPDF and Pillow:

```powershell
.\.venv-data02\Scripts\python.exe -m research.data.freeze_docile_evaluation
```

The audit writes its report and reserved ID manifests to the ignored `.local-data/docile/evaluation-v1/` directory. It fingerprints the input archive and source ID sets and refuses to overwrite an existing output directory.

### Frozen evaluation subsets

| Reserved population | Documents |
| --- | ---: |
| Released reserved split | 500 |
| Eligible English tax invoices | 338 |
| Primary unseen-layout subset | 91 |
| Secondary familiar-layout subset | 247 |
| Eligible reserved invoices quarantined by the duplicate screen | 0 |

The freeze run screened 3,850 PDFs using PyMuPDF 1.27.2.2 and Pillow 12.1.1. It flagged one pair within fitting, outside the pilot. It flagged zero pairs across splits. The primary and secondary sets are disjoint and cover all eligible reserved invoices. The primary set has no layout or source-file group in common with fitting or tuning under the documented grouping rules.

## Annotation coverage and semantic distinctions

Private `training_profile.json` contains per-field document coverage for eligible invoices. The candidate target pool includes:

| Invoice concept | Relevant DocILE labels |
| --- | --- |
| Supplier | `vendor_name`, `vendor_address` |
| Invoice identifier | `document_id` |
| Issue / due date | `date_issue`, `date_due` |
| Gross invoice total | `amount_total_gross` |
| Outstanding amount | `amount_due` |
| Net amount / tax amount | `amount_total_net`, `amount_total_tax` |
| Currency context | `currency_code_amount_due` |
| Purchase or service description | `line_item_description` |
| Quantity / unit | `line_item_quantity`, `line_item_units_of_measure` |
| Gross / net unit price | `line_item_unit_price_gross`, `line_item_unit_price_net` |
| Gross / net row amount | `line_item_amount_gross`, `line_item_amount_net` |
| Other annotated row fields | Inventory in the private profile; exact target set remains to be frozen |

Keep gross and net prices distinct. `amount_due` and `amount_total_gross` are not automatically interchangeable. Missing quantities and prices must not silently become zero. Define coverage, missing-label handling and any supported-field subset in the experiment protocol before final evaluation. A restricted-label study must not be presented as an unrestricted official benchmark score.

The header-task pool can use eligible invoices with header annotations. The line-item-task pool must apply the predeclared annotation-availability rule; 234 eligible training invoices have no annotated line-item fields. Do not silently treat them as proof of an empty purchase table.

## Visual review

First pages from representative one-, two- and three-page pilot invoices, plus the final page of the three-page invoice, were rendered and inspected. They include service billing, advertising schedules, varied header alignment, bordered and borderless row layouts, multiline descriptions, scan noise and repeated page headers. Visual inspection confirms useful layout variation; it does not establish extraction correctness or full dataset representativeness.

Tax invoices include services as well as goods. Do not exclude service invoices merely because they lack a commodity benchmark. The market-insights demonstration must use appropriately matched purchasing data, potentially clearly labelled fictional development records, separately from the extraction benchmark. A legal-service invoice must not be compared with an unrelated commodity price.

Long-document claims must reflect the workload: training documents here have at most three pages. Test token-window boundaries and observed multi-page invoices first. Any constructed longer stress documents must be explicitly labelled diagnostic material and kept separate from the primary benchmark evidence.

## Files and reproduction

Run from the repository root:

```powershell
py .\research\data\prepare_docile_pilot.py
```

The preparation has already been run. The script intentionally refuses to overwrite an existing output directory. Required pilot members are checked before writing, and a temporary sibling directory holds the preparation until all files have been written successfully. Only then is the complete directory renamed to the final output. A failed preparation does not publish partial manifests; existing completed preparations are preserved. Do not rerun it simply to change a split after seeing results.

Private outputs are under `.local-data/docile/preparation-v1/`:

- `training_profile.json`: aggregate coverage, archive SHA-256, split rules and pending checks.
- `manifests/`: released, eligible, fitting, tuning, line-item and pilot ID lists.
- `pilot/`: twelve source PDFs, annotations, OCR and a pilot `train.json`.
- `pilot-resource-check.json`: page/resource consistency checks.
- `visual-review/`: private previews; not application or report artefacts to publish.

Keep all these files outside Git. Only scripts, policies and this aggregate report belong in the code repository, subject to applicable data terms.

## Next milestone

Use DATA-05 to define the supported labels, metrics, matching and resource measurement rules before final scoring.

Official annotation schema: https://github.com/rossumai/docile/blob/main/docile/dataset/document_annotation.py
Official loading and sampling guide: https://github.com/rossumai/docile/blob/main/tutorials/load_and_sample_dataset.md
