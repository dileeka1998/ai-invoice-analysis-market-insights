param(
    [string]$PrivateDirectory = (Join-Path $env:USERPROFILE 'Downloads'),
    [string]$WorkerImage = 'ai-invoice-analysis-market-insights-extraction'
)

$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
Push-Location $repo
try {
    $cache = (Resolve-Path '.local-runs/app04-edge').Path
    $answers = (Resolve-Path '.local-runs/invoice-benchmark/private-cases.json').Path
    $privateFiles = (Resolve-Path -LiteralPath $PrivateDirectory).Path
    $wrapped = (Resolve-Path -LiteralPath (Join-Path $privateFiles 'actual-invoice-3.0.jpg')).Path
    $shaded = (Resolve-Path -LiteralPath (Join-Path $privateFiles 'actual-invoice-4.jpg')).Path
    $stamp = Get-Date -Format 'yyyyMMdd-HHmmss-fff'
    $stage = (New-Item -ItemType Directory ".local-runs/invoice-benchmark/quantity-trial-$stamp").FullName

    $dockerArgs = @(
        'run', '--rm', '--network', 'none', '--pull', 'never', '-w', '/trial', '-e', 'PYTHONDONTWRITEBYTECODE=1',
        '--mount', "type=bind,source=$repo/tools/invoice_benchmark,target=/trial/tools/invoice_benchmark,readonly",
        '--mount', "type=bind,source=$repo/services/extraction,target=/trial/services/extraction,readonly",
        '--mount', "type=bind,source=$repo/research,target=/trial/research,readonly",
        '--mount', "type=bind,source=$repo/contracts,target=/trial/contracts,readonly",
        '--mount', "type=bind,source=$cache,target=/cases,readonly",
        '--mount', "type=bind,source=$answers,target=/answers.json,readonly",
        '--mount', "type=bind,source=$wrapped,target=/private/actual-invoice-3.0.jpg,readonly",
        '--mount', "type=bind,source=$shaded,target=/private/actual-invoice-4.jpg,readonly",
        '--mount', "type=bind,source=$stage,target=/output",
        $WorkerImage, 'python', '-m', 'tools.invoice_benchmark.quantity_trial', 'ocr',
        '--cache', '/cases', '--private-dir', '/private', '--private-answers', '/answers.json', '--stage', '/output'
    )
    docker @dockerArgs
    if ($LASTEXITCODE -ne 0) { throw 'App OCR trial failed.' }

    $trialArgs = @('--cache', $cache, '--private-dir', $privateFiles, '--private-answers', $answers, '--stage', $stage)
    & .\.venv-data02\Scripts\python.exe -m tools.invoice_benchmark.quantity_trial infer @trialArgs
    if ($LASTEXITCODE -ne 0) { throw 'LayoutLMv3 inference trial failed.' }
    & .\.venv-data05\Scripts\python.exe -m tools.invoice_benchmark.quantity_trial score @trialArgs
    if ($LASTEXITCODE -ne 0) { throw 'Quantity trial scoring failed.' }
    Write-Output "Private report is in $stage"
} finally {
    Pop-Location
}
