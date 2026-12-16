param(
    [ValidateSet(300, 600, 1200)]
    [int]$Updates = 300,
    [switch]$Smoke
)

$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Push-Location $root
try {
    $fitPython = '.\.venv-data02\Scripts\python.exe'
    $scoringPython = '.\.venv-data05\Scripts\python.exe'
    $steps = if ($Smoke) { 1 } else { $Updates }
    $arms = @('unsupervised', 'synthetic')
    $checkpoints = @{}
    foreach ($arm in $arms) {
        Write-Host "Checking the $arm initialization"
        & $fitPython -B -m tools.docile_pretraining_study check --arm $arm
        if ($LASTEXITCODE -ne 0) { throw "Backbone check failed for $arm." }
    }
    foreach ($arm in $arms) {
        Write-Host "Training the $arm arm for $steps updates"
        & $fitPython -B -m tools.docile_pretraining_study train --arm $arm --steps $steps |
            Tee-Object -Variable log
        if ($LASTEXITCODE -ne 0) { throw "Fitting failed for $arm." }
        $artifact = @($log | Where-Object { $_ -like 'Private run artifacts: *' })
        if ($artifact.Count -ne 1) { throw "Could not identify the $arm checkpoint." }
        $checkpoints[$arm] = $artifact[0].Substring('Private run artifacts: '.Length)
    }
    $firstIds = Join-Path $checkpoints.unsupervised 'fitting_ids.json'
    $secondIds = Join-Path $checkpoints.synthetic 'fitting_ids.json'
    if ((Get-FileHash $firstIds).Hash -ne (Get-FileHash $secondIds).Hash) {
        throw 'The two arms used different fitting invoices or order.'
    }
    if ($Smoke) {
        Write-Host 'Both one-update runs saved checkpoints and used the same fitting invoice.'
        return
    }

    $reports = @{}
    foreach ($arm in $arms) {
        Write-Host "Scoring the $arm arm on frozen tuning invoices"
        & (Join-Path $PSScriptRoot 'run_layoutlmv3_checkpoint_study.ps1') -Updates $Updates -Checkpoint $checkpoints[$arm] |
            Tee-Object -Variable log
        $artifact = @($log | Where-Object { $_ -like 'Private score: *' })
        if ($artifact.Count -ne 1) { throw "Could not identify the $arm score report." }
        $reports[$arm] = $artifact[0].Substring('Private score: '.Length)
    }
    & $scoringPython -B -m tools.docile_pretraining_study compare --unsupervised $reports.unsupervised --synthetic $reports.synthetic
    if ($LASTEXITCODE -ne 0) { throw 'The tuning reports could not be compared.' }
} finally {
    Pop-Location
}
