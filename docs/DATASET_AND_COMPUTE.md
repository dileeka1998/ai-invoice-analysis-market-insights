# Dataset access and compute setup

Recorded on 9 November 2026. The student reports receiving a DocILE access token. The assistant has not received the token. The annotated archive has now been downloaded and checked by the student; archive structure, training annotations and a 12-invoice pilot have been inspected. Validation annotations remain unopened. See DATA_PILOT.md. No software, GPU drivers, model weights or paid services have been installed or purchased by this setup step.

## Annotated archive download (completed)

The access-request step has been completed by the student. Use the local standard-library downloader from an interactive PowerShell terminal:

```powershell
Set-Location 'C:\Users\dilee\dilee_repos\ai-invoice-analysis-market-insights'
py .\research\data\download_docile.py
```

Paste the token at the hidden prompt, then press Enter. The token is not a command argument, file or shell-history entry. The script requests the official `annotated-trainval.zip`, reports its compressed size, downloads it to `.local-data/docile/` and checks ZIP integrity. It does not extract files or inspect the evaluation labels. `.local-data/` is ignored by the implementation repository's ignore rules.

To verify access and size without downloading, add `--check`. If the command fails, share only the redacted message, not the token, download URL or a screenshot containing either. Existing intact archives are checked and retained. An interrupted `.part` file is restarted, not resumed.

Python is already present on this laptop, and the downloader requires no additional packages. Its compatibility with the downloader does not establish the Python version we will use for the model-training environment; that environment will be selected and pinned separately.

Training inspection and provisional manifests are now prepared; see DATA_PILOT.md. The next task is the model/prediction-contract pilot and remaining split audits. Record applicable access terms with the experiment documentation. The downloader validates ZIP structure/CRC; it does not claim a publisher-provided cryptographic authenticity check.

## DocILE access

1. Open the [official DocILE website](https://docile.rossum.ai/) and follow **Form to get access to the dataset**.
2. The linked form is [Dataset Access Request](https://forms.gle/poJqGXrxoftWrUsc8). The research browser could resolve the link but could not inspect the form contents. Its current fields and terms must be read on the form; the guidance below is not a claim about the exact fields.
3. Where requested, enter the student's real name, a regularly checked email address, ICBT affiliation and non-commercial final-year research purpose. Use an institutional email if available. Do not invent a supervisor email or claim access has already been approved.
4. Read the actual access conditions, including any rules on redistribution, derived artefacts, personal data and hosted processing. Submit the request yourself and retain its date/confirmation.
5. Monitor the submitted email and spam folder for the provider's response. There is no verified turnaround promise. Keep the access token private; do not paste it into chat, repository files, screenshots or notebook outputs.
6. After access is approved, use the [official repository](https://github.com/rossumai/docile) to obtain only the annotated train/validation material needed for the pilot. Do not start by downloading the synthetic and large unlabeled collections. Confirm the actual archive contents and available disk space first.
7. Inspect invoice eligibility, field/row annotations and page/layout coverage, then create manifests. Keep the final evaluation portion separate from the pilot and tuning data.

### Suggested research-purpose text

Use or adapt the following only if the form asks for a project description:

> I am a final-year BSc Software Engineering student at ICBT conducting an approved academic project titled AI-Powered Invoice Analysis and Market Insights System. I plan to compare an OCR-and-rules baseline with fine-tuned LayoutLMv3 for invoice field and line-item extraction, using shared OCR inputs, held-out unseen layouts and reproducible scoring. The study will also examine long-document handling, processing time and memory. Dataset access is requested for non-commercial academic research under the applicable access conditions.

If the form asks about hosted computing, describe the actual proposed environment and seek clarification where its terms are unclear. Hosted GPU processing is conditional on permission under the dataset terms; approval to download data is not automatically permission to redistribute it.

## Available hardware

| Device | Evidence | Practical role |
| --- | --- | --- |
| Main Windows 11 laptop | System query: Intel i7-1165G7, 4 cores / 8 threads, about 15.8 GiB usable RAM, Intel Iris Xe graphics; about 263 GiB free on C: when checked | Primary coding machine; web/API development; data inspection; OCR/rules baseline; small CPU model pilots and CPU inference benchmarking |
| Older HP ProBook 450 G7 | Student screenshot: i5-10210U, 16 GB installed RAM, NVIDIA GeForce MX130 with 2 GB VRAM and Intel UHD graphics | Secondary setup/demo/CPU machine; optional narrowly scoped compatibility or inference checks; not the assumed full fine-tuning machine |
| Hosted or institutional GPU | None arranged | Candidate environment for bounded fine-tuning and larger pilots, subject to data terms, availability and budget |

The presence of an integrated GPU does not prove that the chosen model and training software can use it, or that it accelerates the workload enough. PyTorch's documented validated Intel XPU client list includes Arc/Core Ultra hardware; the older Iris Xe in the i7-1165G7 is not listed there. DirectML supports training and inference on compatible DirectX 12 devices, but that general capability is not proof of LayoutLMv3 training compatibility or speed on this laptop.

The MX130 has dedicated NVIDIA memory, but 2 GB is a tight budget for full model fine-tuning. Compatibility with current software must also be checked. Memory for training includes weights, gradients, optimiser state, activations and runtime overhead. Fitting the downloaded model file is not equivalent to fitting training.

These are planning assessments, not measured benchmark results. Do not spend several days attempting unsupported drivers/backends before proving the main experiment can run.

## Proposed execution plan

1. Use the main laptop for application development and baseline work. Use DocILE precomputed OCR as a candidate shared experiment input, validating coordinates and annotation alignment in the pilot.
2. Run the smallest meaningful CPU pilot first: load a checkpoint, prepare a labelled training example, and execute a forward/backward step. Measure duration and memory before extrapolating. This confirms the pipeline, not final training feasibility.
3. Arrange a hosted or institutional GPU for fine-tuning. Colab is a candidate, not a guaranteed allocation. Test the actual granted device, available memory and model step. No paid resource is authorised by this plan.
4. If the dataset terms permit it, acquire required data directly into a private training environment, keep credentials in its secret facility, and save checkpoints and logs to permitted private storage. Keep notebooks free of sensitive saved outputs.
5. Use small batches, gradient accumulation and supported memory-saving options after validating their effect. Record any frozen layers or parameter-efficient adaptation in the experimental protocol; do not silently change the research method to fit hardware.
6. Save recoverable checkpoints. Estimate total run duration using measured training throughput. Keep tuning runs bounded and avoid final evaluation data.
7. Bring the resulting permitted checkpoint into the application environment and benchmark inference. Train remotely if needed; do not assume the application must depend on a permanently running Colab notebook.
8. Compare baseline and learned-model inference on the same documented measurement environment. Distinguish CPU deployment measurements from any GPU measurements. Record end-to-end OCR time separately when using cached OCR in the extraction experiment.

## Sources checked

- DocILE access and data overview: https://docile.rossum.ai/
- Dataset tooling and precomputed OCR: https://github.com/rossumai/docile
- PyTorch Intel GPU prerequisites: https://docs.pytorch.org/docs/stable/notes/get_start_xpu.html
- Microsoft DirectML training/inference support: https://learn.microsoft.com/en-us/windows/ai/directml/pytorch-windows
- Colab availability and runtime limitations: https://research.google.com/colaboratory/faq.html
