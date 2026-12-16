# Run a locally planned DocILE adaptation study. No test inference or submission.
param(
    [Parameter(Mandatory)][string]$Study,
    [ValidateSet('plan','probe','smoke','check','full')][string]$Stage = 'check'
)
$ErrorActionPreference = 'Stop'
$oldPath = $env:PYTHONPATH
$oldOffline = $env:HF_HUB_OFFLINE
Push-Location (Split-Path -Parent $PSScriptRoot)
try {
    $env:PYTHONPATH = (Resolve-Path '.venv-data05/Lib/site-packages').Path
    $env:HF_HUB_OFFLINE = '1'
    $python = '.\.venv-data02\Scripts\python.exe'
    if ($Stage -eq 'full') {
        & $python -B -u -m tools.docile_matched_run --study $Study
    } elseif ($Stage -eq 'check') {
        & $python -B -u -m tools.docile_matched_run --study $Study --check-only
    } else {
        & $python -B -u -m tools.docile_matched_exposure $Stage --study $Study
    }
    if ($LASTEXITCODE -ne 0) { throw "Matched study stage $Stage failed ($LASTEXITCODE)." }
} finally {
    $env:PYTHONPATH = $oldPath
    $env:HF_HUB_OFFLINE = $oldOffline
    Pop-Location
}
