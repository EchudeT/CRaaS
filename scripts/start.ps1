$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$venvPython = Join-Path $projectRoot 'backend\.venv\Scripts\python.exe'
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
try {
    if (-not (Test-Path -LiteralPath $venvPython)) {
        $pythonCommand = Get-Command python.exe -ErrorAction SilentlyContinue
        if (-not $pythonCommand) {
            throw 'Python 3.11+ is required. Install Python and run this file again.'
        }
        & $pythonCommand.Source -m venv (Join-Path $projectRoot 'backend\.venv')
        if ($LASTEXITCODE -ne 0) { throw 'Unable to create the Python environment.' }
    }
    & $venvPython (Join-Path $PSScriptRoot 'launch.py') @args
    exit $LASTEXITCODE
} catch {
    Write-Host $_.Exception.Message -ForegroundColor Red
    exit 1
}
