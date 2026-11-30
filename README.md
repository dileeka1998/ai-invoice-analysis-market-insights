# AI-Powered Invoice Analysis and Market Insights System

The approved final-year development project combines a controlled invoice-extraction experiment with a web application for verification and traceable spending analysis.

## Technical documentation

- [Shared contracts](contracts/README.md): prediction structures, review workflow, validation and raw DocILE export.
- [Field mappings](docs/FIELD_MAPPING.md): invoice labels, value types and normalisation distinctions.
- [Dataset and compute setup](docs/DATASET_AND_COMPUTE.md): private DocILE acquisition and environment guidance.
- [Data pilot](docs/DATA_PILOT.md): eligibility, provisional split rules, annotation coverage and research limitations.

Application frameworks, the final OCR configuration and deployment have not yet been selected. Separate web, API and AI boundaries will live in this single repository when their implementation starts.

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

## Local progress records

Record future progress in Markdown at `docs/progress/PROGRESS_LOG.md`. Keep dated outcomes, decisions, changed files, executed checks, outstanding work and relevant commit references there for final-report preparation.

The progress folder, local task list, build plan, schedules and review notes are ignored by Git. They are available in the local working copy and are not part of the published repository. Earlier Word progress reports remain unchanged in `docs/progress/` as historical records; future entries use Markdown.

Technical guides, schemas, tests, fictional examples and contract version history remain tracked.
