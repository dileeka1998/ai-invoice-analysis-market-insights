param(
    [Parameter(Mandatory)]
    [string]$BenchmarkRepo,
    [string[]]$DocumentId
)

$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$benchmark = (Resolve-Path $BenchmarkRepo).Path
$corpus = (Resolve-Path (Join-Path $benchmark 'corpus/v1')).Path
$manifest = Get-Content (Join-Path $corpus 'manifest.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$regexPredictions = Join-Path $benchmark 'predictions.json'
$baseline = Get-Content $regexPredictions -Raw -Encoding UTF8 | ConvertFrom-Json
$selected = @($manifest.documents | Where-Object { !$DocumentId -or $_.doc_id -in $DocumentId })
if ($DocumentId -and $selected.Count -ne @($DocumentId | Sort-Object -Unique).Count) {
    throw 'Every selected document must be in the benchmark manifest.'
}
foreach ($document in $selected) {
    $prediction = $baseline.documents.PSObject.Properties[$document.doc_id]
    if ($null -eq $prediction -or $null -eq $prediction.Value) {
        throw "Missing regex prediction for $($document.doc_id)."
    }
}

$out = (New-Item -ItemType Directory -Path (Join-Path $repo ".local-runs/ipp-comparison/$(Get-Date -Format 'yyyyMMdd-HHmmss-fff')")).FullName
$app = Join-Path $out 'app-predictions.json'
$dockerArguments = @(
    'compose', 'run', '--rm', '--no-deps', '-T',
    '--volume', "$($corpus):/corpus:ro",
    '--volume', "$($out):/output",
    '--volume', "$($repo)/tools:/app/tools:ro",
    '--volume', "$($repo)/services/extraction:/app/services/extraction:ro",
    'extraction', 'python', '-B', '-m', 'tools.invoice_benchmark.export_ipp',
    '--corpus', '/corpus', '--output', '/output/app-predictions.json'
)
foreach ($id in $DocumentId) { $dockerArguments += @('--doc-id', $id) }

Push-Location $repo
try {
    & docker @dockerArguments
    if ($LASTEXITCODE -ne 0) { throw 'App extraction export failed.' }
} finally { Pop-Location }

$scoreCorpus = $corpus
if ($DocumentId) {
    $scoreCorpus = (New-Item -ItemType Directory -Path (Join-Path $out 'subset')).FullName
    $manifest.documents = $selected
    $manifest.count = $selected.Count
    [IO.File]::WriteAllText((Join-Path $scoreCorpus 'manifest.json'), ($manifest | ConvertTo-Json -Depth 40))
    $subsetPredictions = [ordered]@{}
    foreach ($document in $selected) {
        $subsetPredictions[$document.doc_id] = $baseline.documents.PSObject.Properties[$document.doc_id].Value
    }
    $baseline.documents = $subsetPredictions
    $regexPredictions = Join-Path $out 'regex-subset-predictions.json'
    [IO.File]::WriteAllText($regexPredictions, ($baseline | ConvertTo-Json -Depth 40))
}
Push-Location $benchmark
try {
    foreach ($system in @(@{ name = 'regex'; predictions = $regexPredictions }, @{ name = 'app'; predictions = $app })) {
        $name = $system.name
        & py -B -m scorer.evaluate $system.predictions --corpus $scoreCorpus --out (Join-Path $out "$name-scores.json") --markdown (Join-Path $out "$name-scores.md")
        if ($LASTEXITCODE -ne 0) { throw "Scoring failed for $name." }
    }
} finally { Pop-Location }

$regex = (Get-Content (Join-Path $out 'regex-scores.json') -Raw -Encoding UTF8 | ConvertFrom-Json).summary
$appScore = (Get-Content (Join-Path $out 'app-scores.json') -Raw -Encoding UTF8 | ConvertFrom-Json).summary
$comparison = @(
    [pscustomobject]@{ Measure = 'Key header fields correct'; Regex = "$($regex.key_fields.correct)/$($regex.key_fields.scored)"; App = "$($appScore.key_fields.correct)/$($appScore.key_fields.scored)" }
    [pscustomobject]@{ Measure = 'All key headers correct'; Regex = "$($regex.fully_correct)/$($regex.documents)"; App = "$($appScore.fully_correct)/$($appScore.documents)" }
    [pscustomobject]@{ Measure = 'Mean line-item F1'; Regex = $regex.line_items.f1_mean; App = $appScore.line_items.f1_mean }
    [pscustomobject]@{ Measure = 'Inconsistent invoices flagged'; Regex = "$($regex.flags.inconsistent_invoices.flagged)/$($regex.flags.inconsistent_invoices.total)"; App = "$($appScore.flags.inconsistent_invoices.flagged)/$($appScore.flags.inconsistent_invoices.total)" }
)
$comparison | Format-Table -AutoSize
Write-Host "Reports: $out"
