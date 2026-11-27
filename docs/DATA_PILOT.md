# Initial DocILE pilot

Recorded: 9 November 2026. This is a training-data feasibility profile, not a model result. No model has been trained, and no extraction score is claimed.

## Observed archive and training data

| Item | Observed count |
| --- | ---: |
| Released training documents | 5,180 |
| Released validation IDs reserved | 500 |
| Validation annotation files opened | 0 |
| English tax invoices in released training | 3,512 |
| Tax invoices with line-item annotations | 3,278 |
| Provisional invoice fitting documents | 2,985 |
| Provisional invoice tuning documents | 527 |
| Pilot invoices selected from fitting portion | 12 |

The 500 reserved IDs represent business documents, not 500 confirmed invoices. Their invoice eligibility and unseen-layout membership will be determined using a policy frozen before final scoring. Reading split ID lists is distinct from reading validation annotations.

The released training collection also contains orders, purchase orders, receipts, proformas, utility bills, sales orders, credit notes and debit notes. Initial eligibility is explicitly `document_type == tax_invoice` and `language == eng`. Do not train on every released training document by default.

All 5,180 released training documents are labelled English in their metadata. They have one to three pages. The selected pilot includes nine one-page, two two-page and one three-page invoice. All 12 source PDF page counts match their annotations and have extracted OCR and annotation files.

## Split procedure

The preparation script uses seed 20261109 and a deterministic group order. Documents with a shared layout ID or shared (source, original filename) are linked into connected components. Entire components go into either fitting or tuning; the target tuning proportion is 15%, achieved here with 527 documents. This also handles transitive links between layouts and original files.

The pilot is a subset of fitting data and is disjoint from tuning and all reserved validation IDs. It is not an evaluation set. The released validation annotations have not been opened. The original archive remains intact; only pilot resources were extracted.

These manifests are provisional, not frozen. PDF-content duplicate checks and a cross-release metadata/layout audit are still pending. Matching file IDs alone cannot rule out visually or byte-identical document content. Do not describe leakage prevention as complete before those checks.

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

Define the prediction contract, finalise supported labels and pilot a model forward/backward step using only fitting pilot documents. Prepare the training environment separately from the general-purpose Python used for these standard-library scripts. Then complete the duplicate audit and freeze the experimental protocol before developing against or scoring the reserved evaluation portion.

Official annotation schema: https://github.com/rossumai/docile/blob/main/docile/dataset/document_annotation.py
Official loading and sampling guide: https://github.com/rossumai/docile/blob/main/tutorials/load_and_sample_dataset.md
