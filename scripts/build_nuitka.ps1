# Build dist\linux-mcp-manager.exe with Nuitka (standalone onefile, console/stdio).
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

if (-not (Test-Path (Join-Path $Root ".venv\Scripts\python.exe"))) {
    python -m venv .venv
}

$Python = Join-Path $Root ".venv\Scripts\python.exe"
& $Python -m pip install -U pip
& $Python -m pip install -e ".[build]"
& $Python (Join-Path $Root "scripts\build_nuitka.py") @args
exit $LASTEXITCODE
