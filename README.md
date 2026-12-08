# AI-Powered Invoice Analysis and Market Insights System

The approved final-year development project combines a controlled invoice-extraction experiment with a web application for verification and traceable spending analysis.

## Technical documentation

- [Shared contracts](contracts/README.md): prediction structures, review workflow, validation and raw DocILE export.
- [Field mappings](docs/FIELD_MAPPING.md): invoice labels, value types and normalisation distinctions.
- [Dataset and compute setup](docs/DATASET_AND_COMPUTE.md): private DocILE acquisition and environment guidance.
- [Data pilot](docs/DATA_PILOT.md): eligibility, provisional split rules, annotation coverage and research limitations.
- The [scoring and measurement protocol](docs/EVALUATION_PROTOCOL.md) defines the planned comparison and reporting rules.

Application frameworks, the final OCR configuration and deployment have not yet been selected. Separate web, API and AI boundaries will live in this single repository when their implementation starts.

## Implementation progress

See the [stage index](docs/progress/README.md) for delivered work and reproducible checks.

- [DATA-03 Shared extraction and review contracts](docs/progress/DATA-03.md): what was implemented, environment setup, example commands, tests and expected outcomes.
- [DATA-04 DocILE split audit and evaluation manifests](docs/progress/DATA-04.md) covers the frozen subsets, audit commands, and expected results.
- [DATA-05 Scoring protocol and DocILE scorer check](docs/progress/DATA-05.md) covers scorer setup, run commands, and expected results.

## Download the research dataset

From this repository in an interactive PowerShell terminal, run:

```powershell
py .\research\data\download_docile.py
```

Paste the token only at the hidden prompt. The archive is saved to the Git-ignored `.local-data/docile/` folder. See the dataset/compute guide for details.

## Validate the contracts

With the contract-validation environment prepared as described in the contract guide:

```powershell
.\.venv-contracts\Scripts\python.exe -m contracts.validate --examples
.\.venv-contracts\Scripts\python.exe -m unittest discover -s tests -v
```

These checks use fictional records. They do not train a model or establish extraction accuracy. Model weights, restricted datasets, credentials and local run outputs stay outside Git.
