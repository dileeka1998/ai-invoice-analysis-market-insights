param(
    [Parameter(Mandatory)]
    [string]$BenchmarkRepo,
    [string]$ResumeRun,
    [switch]$Check
)

$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$benchmark = (Resolve-Path $BenchmarkRepo).Path
$holdout = Join-Path $repo '.local-runs/layoutlmv3-holdout/synthetic-pilot-v1'
$freezePath = Join-Path $holdout 'freeze.json'
$manifestPath = Join-Path $holdout 'manifest.json'
$developmentPath = Join-Path $repo '.local-runs/ipp-comparison/20261214-115417-602/app-predictions.json'

function Assert-FileHash([string]$Path, [string]$Expected) {
    if ((Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash -ne $Expected) {
        throw "Fingerprint differs for $Path."
    }
}

$freeze = Get-Content -LiteralPath $freezePath -Raw -Encoding UTF8 | ConvertFrom-Json
$development = Get-Content -LiteralPath $developmentPath -Raw -Encoding UTF8 | ConvertFrom-Json
$candidate = (Get-Content -LiteralPath (Join-Path $repo '.local-runs/layoutlmv3-checkpoint-study/candidate-600.json') -Raw -Encoding UTF8 | ConvertFrom-Json).methods.layoutlmv3
$checkpoint = (Resolve-Path (Join-Path $repo $candidate.checkpoint)).Path
if ($freeze.split -ne 'holdout' -or
    $development.manifest_sha256 -ne $freeze.development_manifest_sha256 -or
    $development.checkpoint_revision -ne "sha256:$($candidate.checkpoint_sha256)" -or
    $candidate.training_updates -ne 600 -or
    $development.amount_column_resolution_mode -ne 'price-and-quantity' -or
    $null -eq $development.split_amount_recovery_rows) {
    throw 'The frozen holdout or selected development configuration differs from the recorded experiment.'
}
Assert-FileHash $checkpoint $candidate.checkpoint_sha256
Assert-FileHash $manifestPath $freeze.manifest_sha256
Assert-FileHash (Join-Path $holdout 'generate.py') $freeze.generator_sha256
foreach ($scorerFile in @('score.py', 'evaluate.py')) {
    Assert-FileHash (Join-Path (Join-Path $benchmark 'scorer') $scorerFile) $freeze.scorer_sha256.PSObject.Properties[$scorerFile].Value
}

$manifest = Get-Content -LiteralPath $manifestPath -Raw -Encoding UTF8 | ConvertFrom-Json
$families = @($manifest.documents | Group-Object base_id)
if ($manifest.split -ne 'holdout' -or $manifest.documents.Count -ne $freeze.documents -or
    @($manifest.documents.doc_id | Sort-Object -Unique).Count -ne $freeze.documents -or
    $families.Count -ne @($freeze.layouts.PSObject.Properties).Count) {
    throw 'The holdout case list differs from the frozen pilot.'
}
foreach ($family in $families) {
    if ($family.Count -ne $freeze.layouts.PSObject.Properties[$family.Name].Value) {
        throw "Frozen layout count differs for $($family.Name)."
    }
}
foreach ($case in $manifest.documents) {
    if ($case.file -notmatch '^documents/[a-zA-Z0-9._-]+\.(pdf|png|jpg|jpeg)$') {
        throw "Unexpected source path for $($case.doc_id)."
    }
    Assert-FileHash (Join-Path $holdout $case.file) $case.sha256
}

Write-Host "Verified $($freeze.documents) holdout invoices across $($families.Count) layout families, the scorer, and the 600-update checkpoint."
if ($Check) { return }

$modelCache = (Resolve-Path (Join-Path $repo '.local-models')).Path
$resolvedFlags = @('--resolve-quantity-amount-conflicts', '--recover-split-amounts')
$freezeHash = (Get-FileHash -LiteralPath $freezePath -Algorithm SHA256).Hash.ToLowerInvariant()
$developmentHash = (Get-FileHash -LiteralPath $developmentPath -Algorithm SHA256).Hash.ToLowerInvariant()
if ($ResumeRun) {
    $out = (Resolve-Path -LiteralPath $ResumeRun).Path
    $previous = Get-Content -LiteralPath (Join-Path $out 'provenance.json') -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($previous.holdout_manifest_sha256 -ne $freeze.manifest_sha256 -or
        $previous.holdout_freeze_sha256 -ne $freezeHash -or
        $previous.development_report_sha256 -ne $developmentHash -or
        $previous.layoutlmv3_checkpoint_sha256 -ne $candidate.checkpoint_sha256 -or
        ($previous.layoutlmv3_flags -join ',') -cne ($resolvedFlags -join ',')) {
        throw 'The partial run does not match the frozen experiment.'
    }
    $imageRef = $previous.image
} else {
    $imageRef = 'invoice-ipp-layoutlmv3:latest'
}
$image = & docker image inspect $imageRef --format '{{.Id}}'
if ($LASTEXITCODE -ne 0 -or $image -notmatch '^sha256:[0-9a-f]{64}$') {
    throw 'The original local benchmark image is required.'
}
if (!$ResumeRun) {
    $out = (New-Item -ItemType Directory -Path (Join-Path $repo ".local-runs/layoutlmv3-holdout/results/$(Get-Date -Format 'yyyyMMdd-HHmmss-fff')")).FullName
    $provenance = [ordered]@{
        image = $image
        holdout_manifest_sha256 = $freeze.manifest_sha256
        holdout_freeze_sha256 = $freezeHash
        development_report_sha256 = $developmentHash
        scorer_sha256 = $freeze.scorer_sha256
        layoutlmv3_checkpoint_sha256 = $candidate.checkpoint_sha256
        layoutlmv3_flags = $resolvedFlags
    }
    $provenance | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $out 'provenance.json') -Encoding UTF8
}

$scoringCorpus = Join-Path $out 'scorer-input'
& py -B (Join-Path $PSScriptRoot 'prepare_holdout_scoring.py') $manifestPath $scoringCorpus
if ($LASTEXITCODE -ne 0) { throw "Could not prepare the scorer's metadata. Reports are in $out." }

$mounts = @(
    '--volume', "$($holdout):/corpus:ro",
    '--volume', "$($out):/output",
    '--volume', "$($repo)/tools:/app/tools:ro",
    '--volume', "$($repo)/services/extraction:/app/services/extraction:ro"
)
$modelMounts = @(
    '--env', 'LAYOUTLMV3_CHECKPOINT=invoice-model.safetensors',
    '--volume', "$($modelCache):/app/.local-models:ro",
    '--volume', "$($checkpoint):/opt/invoice-checkpoints/invoice-model.safetensors:ro"
)
$pipelines = @('ocr-rules', 'layoutlmv3')
$exports = @{}
foreach ($pipeline in $pipelines) {
    $extraMounts = @()
    $flags = @()
    if ($pipeline -eq 'layoutlmv3') {
        $extraMounts = $modelMounts
        $flags = $resolvedFlags
    }
    $predictions = Join-Path $out "$pipeline-predictions.json"
    $argsForDocker = @('run', '--rm', '--pull', 'never', '--network', 'none', '--env', "EXTRACTION_PIPELINE=$pipeline") +
        $mounts + $extraMounts + @($image, 'python', '-B', '-m', 'tools.invoice_benchmark.export_ipp',
        '--corpus', '/corpus', '--output', "/output/$pipeline-predictions.json") + $flags
    if (Test-Path -LiteralPath $predictions -PathType Leaf) {
        Write-Host "Checking saved $pipeline predictions"
    } else {
        Write-Host "Exporting $pipeline"
        & docker @argsForDocker | Out-Host
        if ($LASTEXITCODE -ne 0) { throw "$pipeline export failed. Partial reports are in $out." }
    }
    $report = Get-Content -LiteralPath $predictions -Raw -Encoding UTF8 | ConvertFrom-Json
    $reportedIds = @($report.documents.PSObject.Properties.Name | Sort-Object)
    if ($report.pipeline -ne $pipeline -or $report.manifest_sha256 -ne $freeze.manifest_sha256 -or
        ($reportedIds -join ',') -cne (($manifest.documents.doc_id | Sort-Object) -join ',')) {
        throw "Export did not cover the complete frozen pilot. Reports are in $out."
    }
    if ($pipeline -eq 'layoutlmv3' -and ($report.checkpoint_revision -ne "sha256:$($candidate.checkpoint_sha256)" -or
        $report.amount_column_resolution_mode -ne 'price-and-quantity' -or $null -eq $report.split_amount_recovery_rows)) {
        throw "LayoutLMv3 export configuration differs from the candidate. Reports are in $out."
    }
    $exports[$pipeline] = $report
}

$comparison = foreach ($pipeline in $pipelines) {
    $report = $exports[$pipeline]
    $predictions = Join-Path $out "$pipeline-predictions.json"
    $scores = Join-Path $out "$pipeline-scores.json"
    Push-Location $benchmark
    try {
        & py -B -m scorer.evaluate $predictions --corpus $scoringCorpus --out $scores --markdown (Join-Path $out "$pipeline-scores.md") | Out-Host
        if ($LASTEXITCODE -ne 0) { throw "$pipeline scoring failed. Reports are in $out." }
    } finally { Pop-Location }
    $summary = (Get-Content -LiteralPath $scores -Raw -Encoding UTF8 | ConvertFrom-Json).summary
    [pscustomobject]@{
        Pipeline = $pipeline
        KeyHeadersCorrect = "$($summary.key_fields.correct)/$($summary.key_fields.scored)"
        MeanLineItemF1 = $summary.line_items.f1_mean
        AllLinesCorrect = "$($summary.line_items.all_lines_right)/$($summary.line_items.docs)"
        ExportFailures = @($report.failures.PSObject.Properties).Count
    }
}
$comparison | Export-Csv -LiteralPath (Join-Path $out 'comparison.csv') -NoTypeInformation
$comparison | Format-Table -AutoSize
Write-Host "Reports: $out"
