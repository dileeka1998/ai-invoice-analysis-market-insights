param(
    [Parameter(Mandatory)]
    [string]$ScoredRun,
    [string[]]$DocumentId = @(
        'holdout-v1-stacked-charges-1', 'holdout-v1-split-ledgers-1',
        'holdout-v1-leading-totals-1', 'holdout-v1-leading-totals-3',
        'holdout-v1-wrapped-services-1'
    ),
    [switch]$DeskewTrial
)

$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$scored = (Resolve-Path -LiteralPath $ScoredRun).Path
$pilot = (Resolve-Path (Join-Path $repo '.local-runs/layoutlmv3-holdout/synthetic-pilot-v1')).Path
$provenance = Get-Content -LiteralPath (Join-Path $scored 'provenance.json') -Raw -Encoding UTF8 | ConvertFrom-Json
if ($provenance.image -notmatch '^sha256:[0-9a-f]{64}$') {
    throw 'Expected the local image ID recorded by the scored run.'
}
$out = (New-Item -ItemType Directory -Path (Join-Path $repo ".local-runs/layoutlmv3-holdout/diagnosis/$(Get-Date -Format 'yyyyMMdd-HHmmss-fff')")).FullName
$dockerArgs = @(
    'run', '--rm', '--pull', 'never', '--network', 'none',
    '--volume', "$($pilot):/pilot:ro",
    '--volume', "$($scored):/scored:ro",
    '--volume', "$($out):/output",
    '--volume', "$($repo)/tools:/app/tools:ro",
    '--volume', "$($repo)/services/extraction:/app/services/extraction:ro"
)
if ($DeskewTrial) {
    if (!$PSBoundParameters.ContainsKey('DocumentId')) {
        $DocumentId = @('holdout-v1-leading-totals-1', 'holdout-v1-leading-totals-2', 'holdout-v1-leading-totals-3')
    }
    $module = 'tools.invoice_benchmark.trial_deskew_rows'
    $report = 'deskew-trial.json'
} else {
    $candidate = (Get-Content -LiteralPath (Join-Path $repo '.local-runs/layoutlmv3-checkpoint-study/candidate-600.json') -Raw -Encoding UTF8 | ConvertFrom-Json).methods.layoutlmv3
    $checkpoint = (Resolve-Path (Join-Path $repo $candidate.checkpoint)).Path
    $modelCache = (Resolve-Path (Join-Path $repo '.local-models')).Path
    $dockerArgs += @(
        '--volume', "$($modelCache):/app/.local-models:ro",
        '--volume', "$($checkpoint):/opt/invoice-checkpoints/invoice-model.safetensors:ro"
    )
    $module = 'tools.invoice_benchmark.trace_synthetic_rows'
    $report = 'row-trace.json'
}
$dockerArgs += @(
    $provenance.image, 'python', '-B', '-m', $module,
    '--corpus', '/pilot', '--scored-run', '/scored',
    '--output', "/output/$report"
)
if (!$DeskewTrial) { $dockerArgs += @('--checkpoint', '/opt/invoice-checkpoints/invoice-model.safetensors') }
foreach ($id in $DocumentId) { $dockerArgs += @('--doc-id', $id) }
& docker @dockerArgs
if ($LASTEXITCODE -ne 0) { throw 'Pilot row diagnosis failed.' }
Write-Host "Trace: $(Join-Path $out $report)"
