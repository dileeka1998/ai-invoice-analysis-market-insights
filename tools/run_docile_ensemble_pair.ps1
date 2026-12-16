# Run from an interactive terminal. No portal actions or token arguments.
param(
    [ValidateSet('check','smoke','full')][string]$Stage = 'smoke',
    [string]$Run = '.local-runs/docile-organizer-reproduction/ensemble-pair-20261215-01'
)
$ErrorActionPreference = 'Stop'
$oldPath = $env:PYTHONPATH
$oldOffline = $env:HF_HUB_OFFLINE
Push-Location (Split-Path -Parent $PSScriptRoot)
try {
    $env:PYTHONPATH = (Resolve-Path '.venv-data05/Lib/site-packages').Path
    $env:HF_HUB_OFFLINE = '1'
    & .\.venv-data02\Scripts\python.exe -B -u -m tools.docile_ensemble_test_pair $Stage --run $Run
    if ($LASTEXITCODE -ne 0) { throw "Ensemble pair $Stage failed ($LASTEXITCODE)." }
} finally {
    $env:PYTHONPATH = $oldPath
    $env:HF_HUB_OFFLINE = $oldOffline
    Pop-Location
}
