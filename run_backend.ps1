param(
    [int]$Port = 8000,
    [switch]$HotReload,
    # Dangerous: WatchFiles scans whole repo (boss_vue, .venv, etc.) — often freezes on Windows
    [switch]$WatchEntireRepo
)
$ErrorActionPreference = "Stop"
$Root = if ($PSScriptRoot) { $PSScriptRoot } else { (Get-Location).Path }
Set-Location $Root
Write-Host "Uvicorn http://127.0.0.1:$Port/ (Vite 请设 VITE_DEV_API_TARGET=http://127.0.0.1:$Port )`n"
$env:PYTHONUNBUFFERED = "1"
$Uvicorn = Join-Path $Root ".venv\Scripts\uvicorn.exe"
if (-not (Test-Path $Uvicorn)) {
    Write-Error "Missing $Uvicorn - create .venv and install requirements first."
}
$BaseArgs = @(
    "main:app",
    "--host", "127.0.0.1",
    "--port", "$Port"
)
if ($WatchEntireRepo) {
    Write-Host "WARNING: --reload on full repo — can hang after 'Started reloader'. Prefer -HotReload.`n"
    & $Uvicorn @BaseArgs --reload
} elseif ($HotReload) {
    $AppDir = Join-Path $Root "app"
    Write-Host "Hot reload: --reload-dir $AppDir only. Edit root main.py -> restart manually.`n"
    & $Uvicorn @BaseArgs --reload --reload-dir $AppDir
} else {
    Write-Host "No --reload (fastest). If stuck after 'Started reloader', you ran full-tree --reload -> use: .\run_backend.ps1 -HotReload`n"
    & $Uvicorn @BaseArgs
}
