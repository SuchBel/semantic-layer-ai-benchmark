# Create .venv (if missing) and install pinned dependencies.
$root = Split-Path -Parent $PSScriptRoot
$venv = Join-Path $root '.venv'
$py = Join-Path $venv 'Scripts\python.exe'
if (-not (Test-Path $py)) {
    foreach ($v in '3.12', '3.11', '3.13', '3.10') {
        & py "-$v" -c 'pass' 2>$null
        if ($LASTEXITCODE -eq 0) { & py "-$v" -m venv $venv; break }
    }
    if (-not (Test-Path $py)) { & python -m venv $venv }
}
if (-not (Test-Path $py)) { Write-Error 'Could not create .venv. Install Python 3.12.'; exit 1 }
& $py -m pip install --disable-pip-version-check -r (Join-Path $root 'requirements.txt')
exit $LASTEXITCODE
