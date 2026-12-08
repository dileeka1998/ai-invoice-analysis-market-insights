# DATA-04 DocILE split audit and evaluation manifests

[Stage index](README.md) | [Project README](../../README.md)

DATA-04 checks whether the fitting, tuning, and reserved evaluation sets share invoice IDs, layouts, or duplicate documents. It freezes the primary unseen-layout and secondary familiar-layout sets before either extractor is scored. [Evaluation policy](../DATA_PILOT.md#evaluation-subset-policy)

## Recorded results

| Check | Result |
| --- | ---: |
| Fitting and tuning invoices | 2,985 fitting and 527 tuning |
| Pilot invoices | 12, all in fitting |
| Layout or source-file groups shared by fitting and tuning | 0 |
| Byte-identical duplicate groups across 5,680 released PDFs | 0 |
| Render and OCR duplicate screen | 3,850 PDFs, one candidate pair within fitting, zero across splits |
| Eligible reserved English tax invoices | 338 of 500 reserved documents |
| Frozen primary unseen-layout subset | 91 |
| Frozen secondary familiar-layout subset | 247 |
| Reserved invoices quarantined by the duplicate screen | 0 |

The fitting pair falls outside the pilot. Each primary invoice belongs to the reserved split and has a known layout with no direct or transitive layout or source-file link to fitting or tuning. The document screen can miss near-duplicates when cropping, rotation, or OCR differences change the fingerprints.

## Setup

Use PowerShell from the repository root. The recorded run used Python 3.14. The full audit needs the private DocILE archive at `.local-data/docile/annotated-trainval.zip` and the existing prepared manifests under `.local-data/docile/preparation-v1/manifests/`. If either input is missing, follow the dataset acquisition and pilot preparation instructions. [Dataset setup](../DATASET_AND_COMPUTE.md) · [Pilot preparation](../DATA_PILOT.md#files-and-reproduction)

If the existing DATA-02 environment is available, use it:

```powershell
$python = '.\.venv-data02\Scripts\python.exe'
```

For a fresh audit environment, create it with Python 3.14 and install the rendering dependencies used for the recorded run:

```powershell
py -3.14 -m venv .venv-data04
$python = '.\.venv-data04\Scripts\python.exe'
& $python -m pip install PyMuPDF==1.27.2.2 Pillow==12.1.1
```

## Run the checks

Run the focused tests and the read-only split audit:

```powershell
& $python -m unittest discover -s tests -p test_audit_docile_splits.py -v
& $python -m research.data.audit_docile_splits
```

The five focused tests use synthetic data. The read-only audit checks membership against the release lists, checks the fitting/tuning layout groups, and hashes all released PDFs. Its JSON output should show zero byte-identical groups and zero reserved annotation files opened for the recorded archive.

To create the frozen evaluation manifests for the first time, run:

```powershell
& $python -m research.data.freeze_docile_evaluation
```

The full audit reads eligibility and layout metadata from the reserved annotation files. Field labels are outside the audit, and no extractor or scorer runs. Expect progress messages during rendering, followed by a JSON report with `status: frozen` and counts of 91 primary and 247 secondary invoices.

If `.local-data/docile/evaluation-v1/` already exists, inspect its report. For a repeat run, choose a new output directory under `.local-data/` because the tool protects existing manifests.

```powershell
Get-Content .\.local-data\docile\evaluation-v1\audit.json
& $python -m research.data.freeze_docile_evaluation --output .local-data/docile/evaluation-v1-recheck
```

If the audit reports `review_required`, inspect the private audit report and candidate pairs. That run produces no frozen manifests.

## Private outputs

| Output | Contents |
| --- | --- |
| `audit.json` | Policy version, input fingerprints, split counts, and screening results |
| `duplicate_pairs.json` | Flagged candidate pairs with document IDs and reasons |
| `manifests/primary_unseen_layout_ids.json` | IDs for the primary evaluation set |
| `manifests/secondary_familiar_layout_ids.json` | IDs for the familiar-layout evaluation set |

The archive, manifests, and candidate pairs stay in the Git-ignored `.local-data/` directory. DATA-05 uses the frozen subsets when defining the scoring and measurement protocol.
