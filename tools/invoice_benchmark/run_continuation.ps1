param(
    [Parameter(Mandatory)]
    [ValidateSet('short', 'extended', 'native-holdout')]
    [string]$Cohort,

    [switch]$DownloadFixtures,

    [switch]$NativePdf
)

$ErrorActionPreference = 'Stop'
if ($Cohort -eq 'native-holdout' -and !$NativePdf) {
    throw 'Select -NativePdf for the PDF text-layer holdout.'
}
$root = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$tool = $PSScriptRoot
$src = Join-Path $root 'services/extraction'
$cache = Join-Path $root '.local-runs/app04-edge'
$runRoot = Join-Path $root '.local-runs/invoice-benchmark'
$selection = Join-Path $tool "continuation_cases/$Cohort.json"
foreach ($dir in @($cache, $runRoot)) {
    New-Item -ItemType Directory -Force $dir | Out-Null
}
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss-fff'
$outputLabel = if ($NativePdf) { "native-$Cohort" } else { $Cohort }
$out = Join-Path $runRoot "continuation/$outputLabel-$stamp"
New-Item -ItemType Directory -Path $out -Force | Out-Null

$freeze = Get-Content (Join-Path $runRoot 'fallback-v1-freeze.json') -Raw | ConvertFrom-Json
foreach ($entry in $freeze.files) {
    # The benchmark calls its own baseline and never starts the production worker.
    if ($entry.path -eq 'services/extraction/worker.py') { continue }
    $actual = (Get-FileHash -LiteralPath (Join-Path $root $entry.path)).Hash
    if ($actual -ne $entry.sha256) { throw "Frozen benchmark input changed: $($entry.path)" }
}
if ($Cohort -eq 'native-holdout') {
    $nativeFreeze = Get-Content (Join-Path $runRoot 'native-pdf-v1-freeze.json') -Raw | ConvertFrom-Json
    foreach ($entry in $nativeFreeze) {
        if ((Get-FileHash -LiteralPath (Join-Path $root $entry.path)).Hash -ne $entry.sha256) {
            throw "Frozen native PDF input changed: $($entry.path)"
        }
    }
}
if (!$NativePdf) {
    $image = docker image inspect invoice-benchmark-paddle --format '{{.Id}}'
    if ($LASTEXITCODE -ne 0 -or $image -ne $freeze.candidate_image) {
        throw 'The installed Paddle image differs from the frozen image.'
    }
}

$mounts = @(
    '--mount', "type=bind,source=$tool,target=/app/tools/invoice_benchmark,readonly",
    '--mount', "type=bind,source=$selection,target=/app/tools/invoice_benchmark/cases.json,readonly",
    '--mount', "type=bind,source=$src,target=/app/services/extraction,readonly",
    '--mount', "type=bind,source=$out,target=/output"
)
$baselineCache = @('--network', 'none', '--mount', "type=bind,source=$cache,target=/cases,readonly")
$download = @()
if ($DownloadFixtures) {
    $baselineCache = @('--mount', "type=bind,source=$cache,target=/cases")
    $download = @('--download')
}

docker run --rm @mounts @baselineCache invoice-app03-check-extraction python -m tools.invoice_benchmark run `
    --engine baseline --split holdout --cache /cases @download --output /output/baseline.json
if ($LASTEXITCODE -ne 0) { throw 'Baseline run failed.' }

if ($NativePdf) {
    $candidate = 'native-pdf.json'
    docker run --rm --network none @mounts `
        --mount "type=bind,source=$cache,target=/cases,readonly" `
        invoice-app03-check-extraction python -m tools.invoice_benchmark.native_pdf `
        --cache /cases --output "/output/$candidate"
} else {
    $candidate = 'fallback.json'
    docker run --rm --network none --shm-size 1g @mounts `
        --mount "type=bind,source=$cache,target=/cases,readonly" `
        --mount 'type=volume,source=invoice-paddle-models,target=/root/.paddlex' `
        invoice-benchmark-paddle python -m tools.invoice_benchmark run `
        --engine fallback --split holdout --cache /cases --output "/output/$candidate"
}
if ($LASTEXITCODE -ne 0) { throw 'Candidate run failed.' }

Push-Location $root
try {
    py -m tools.invoice_benchmark compare (Join-Path $out 'baseline.json') (Join-Path $out $candidate)
    if ($LASTEXITCODE -ne 0) { throw 'Report comparison failed.' }
} finally {
    Pop-Location
}
Write-Output "Reports: $out"
