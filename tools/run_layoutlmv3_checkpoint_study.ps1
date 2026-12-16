param(
    [Parameter(Mandatory)]
    [ValidateSet(300, 600, 1200)]
    [int]$Updates,

    [string]$Checkpoint,

    [string]$WindowRun,

    [switch]$Smoke
)

$ErrorActionPreference = 'Stop'
if ($Smoke -and $Updates -ne 300) { throw 'Use -Updates 300 with -Smoke to reuse the reference checkpoint.' }
$modeArgs = @(if ($Smoke) { '--smoke' })

function Write-StudyProgress {
    param(
        [int]$Id,
        [string]$Activity,
        [int]$Done,
        [int]$Total,
        [string]$Unit
    )
    if ($Total -eq 0) {
        Write-Progress -Id $Id -Activity $Activity -Status 'Preparing…'
        return
    }
    $status = if ($Done -eq $Total) { "$Done/$Total $Unit. Finalizing…" } else { "$Done/$Total $Unit" }
    Write-Progress -Id $Id -Activity $Activity -Status $status -PercentComplete (100 * $Done / $Total)
}

$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Push-Location $root
try {
    $trainingPython = '.\.venv-data02\Scripts\python.exe'
    $scoringPython = '.\.venv-data05\Scripts\python.exe'
    $reference = Get-Content '.local-data/docile/eval01-freeze-v1/manifest.json' -Raw | ConvertFrom-Json
    if (!$Checkpoint -and $Updates -eq 300) {
        $Checkpoint = Split-Path $reference.methods.layoutlmv3.checkpoint -Parent
    }
    if (!$Checkpoint) {
        if ($WindowRun) { throw 'Supply -Checkpoint when resuming scoring from -WindowRun.' }
        $minutes = if ($Updates -eq 600) { 90 } else { 150 }
        $activity = "Training LayoutLMv3 ($Updates updates)"
        Write-StudyProgress 1 $activity 0 $Updates 'updates'
        & $trainingPython -m research.model.train_invoice_model train --steps $Updates --minutes $minutes --threads 4 |
            ForEach-Object {
                if ($_ -match '^Completed (\d+)/(\d+) fitting updates\.$') {
                    Write-StudyProgress 1 $activity ([int]$Matches[1]) ([int]$Matches[2]) 'updates'
                    if ([Console]::IsOutputRedirected) { $_ }
                } else { $_ }
            } | Tee-Object -Variable trainingOutput
        if ($LASTEXITCODE -ne 0) { throw 'Training failed.' }
        Write-Progress -Id 1 -Activity $activity -Completed
        $artifact = @($trainingOutput | Where-Object { $_ -like 'Private run artifacts: *' })
        if ($artifact.Count -ne 1) { throw 'Could not identify the saved training checkpoint.' }
        $Checkpoint = $artifact[0].Substring('Private run artifacts: '.Length)
    }

    $training = Get-Content (Join-Path $Checkpoint 'training.json') -Raw | ConvertFrom-Json
    if ($training.completed_steps -ne $Updates) {
        throw "Checkpoint completed $($training.completed_steps) of the requested $Updates updates."
    }
    $referenceRun = Split-Path $reference.methods.layoutlmv3.checkpoint -Parent
    $referenceIds = Get-Content (Join-Path $referenceRun 'fitting_ids.json') -Raw | ConvertFrom-Json
    $fittingIds = Get-Content (Join-Path $Checkpoint 'fitting_ids.json') -Raw | ConvertFrom-Json
    if ($fittingIds.Count -ne $Updates -or $referenceIds.Count -ne 300 -or
        (Compare-Object $referenceIds ($fittingIds | Select-Object -First 300) -SyncWindow 0)) {
        throw 'The checkpoint does not share the reference fitting sample order.'
    }

    if (!$WindowRun) {
        $activity = "Predicting with $Updates updates"
        Write-StudyProgress 2 $activity 0 0 'invoices'
        & $trainingPython -m tools.layoutlmv3_checkpoint_study predict --checkpoint $Checkpoint @modeArgs |
            ForEach-Object {
                if ($_ -match '^Prediction progress: (\d+)/(\d+)$') {
                    Write-StudyProgress 2 $activity ([int]$Matches[1]) ([int]$Matches[2]) 'invoices'
                    if ([Console]::IsOutputRedirected) { $_ }
                } else { $_ }
            } | Tee-Object -Variable predictionOutput
        if ($LASTEXITCODE -ne 0) { throw 'Windowed prediction failed.' }
        Write-Progress -Id 2 -Activity $activity -Completed
        $artifact = @($predictionOutput | Where-Object { $_ -like 'Private predictions: *' })
        if ($artifact.Count -ne 1) { throw 'Could not identify the saved windowed predictions.' }
        $WindowRun = $artifact[0].Substring('Private predictions: '.Length)
    }
    $activity = "Scoring $Updates-update predictions"
    Write-StudyProgress 3 $activity 0 0 'invoices'
    & $scoringPython -m tools.layoutlmv3_checkpoint_study score --checkpoint $Checkpoint --window-run $WindowRun @modeArgs |
        ForEach-Object {
            if ($_ -match '^Scored (\d+)/(\d+) tuning invoices\.$') {
                Write-StudyProgress 3 $activity ([int]$Matches[1]) ([int]$Matches[2]) 'invoices'
                if ([Console]::IsOutputRedirected) { $_ }
            } else { $_ }
        }
    if ($LASTEXITCODE -ne 0) { throw 'Development scoring failed.' }
} finally {
    Write-Progress -Id 1 -Activity 'Training LayoutLMv3' -Completed
    Write-Progress -Id 2 -Activity 'Predicting invoices' -Completed
    Write-Progress -Id 3 -Activity 'Scoring invoices' -Completed
    Pop-Location
}
