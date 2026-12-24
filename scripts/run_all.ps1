# Load the raw data, build and test the dbt models, run pytest. Output is also saved to logs\run_all.txt.
$root = Split-Path -Parent $PSScriptRoot
$py = Join-Path $root '.venv\Scripts\python.exe'
$dbt = Join-Path $root '.venv\Scripts\dbt.exe'
if (-not (Test-Path $py)) { Write-Error 'Run scripts\setup.ps1 first.'; exit 1 }

$logDir = Join-Path $root 'logs'
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$log = Join-Path $logDir 'run_all.txt'
Set-Content -Path $log -Value "run_all $(Get-Date -Format s)" -Encoding UTF8

$env:PYTHONUTF8 = '1'
$env:DO_NOT_TRACK = '1'

function Step($label, $dir, [scriptblock]$cmd) {
    $head = "`n== $label"
    Write-Host $head
    Add-Content -Path $log -Value $head -Encoding UTF8
    Push-Location $dir
    & $cmd 2>&1 | ForEach-Object { Write-Host "$_"; Add-Content -Path $log -Value "$_" -Encoding UTF8 }
    $code = $LASTEXITCODE
    Pop-Location
    if ($code -ne 0) {
        Add-Content -Path $log -Value "RESULT: FAILED at $label" -Encoding UTF8
        Write-Host "FAILED at $label"
        exit $code
    }
}

Step 'Load raw CSVs' $root { & $py src\load_raw.py }
Step 'dbt build' (Join-Path $root 'dbt') { & $dbt build --profiles-dir . }
Step 'pytest' $root { & $py -m pytest -q }
Step 'Definition-change test' $root { & $py src\definition_change.py }

Add-Content -Path $log -Value "`nRESULT: OK" -Encoding UTF8
Write-Host "`nRESULT: OK"
