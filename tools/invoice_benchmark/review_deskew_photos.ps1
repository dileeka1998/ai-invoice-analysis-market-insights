param(
    [Parameter(Mandatory)]
    [string]$PhotoDirectory
)

$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$photos = (Resolve-Path -LiteralPath $PhotoDirectory).Path
if (!(Test-Path -LiteralPath $photos -PathType Container)) { throw 'Choose a directory of JPEG or PNG invoices.' }
$out = (New-Item -ItemType Directory -Path (Join-Path $repo ".local-runs/deskew-photo-review/$(Get-Date -Format 'yyyyMMdd-HHmmss-fff')")).FullName
$dockerArgs = @(
    'run', '--rm', '--pull', 'never', '--network', 'none',
    '--volume', "$($photos):/photos:ro",
    '--volume', "$($out):/output",
    '--volume', "$($repo)/tools:/app/tools:ro",
    '--volume', "$($repo)/services/extraction:/app/services/extraction:ro",
    'invoice-ipp-layoutlmv3:latest', 'python', '-B', '-m', 'tools.invoice_benchmark.review_deskew_photos',
    '--photos', '/photos', '--output', '/output'
)
& docker @dockerArgs
if ($LASTEXITCODE -ne 0) { throw "Photo review did not finish. Output directory is $out." }
Write-Host "Reports: $out"
