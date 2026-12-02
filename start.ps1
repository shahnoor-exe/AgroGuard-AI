# ============================================================
#  CropDesk — START SCRIPT
#  Starts the FastAPI + React Web App at http://localhost:8000
# ============================================================

$Root    = Split-Path -Parent $MyInvocation.MyCommand.Path
$Backend = Join-Path $Root "smartcrop_backend"

Write-Host ""
Write-Host "======================================" -ForegroundColor Cyan
Write-Host "  CropDesk - Starting..." -ForegroundColor Cyan
Write-Host "======================================" -ForegroundColor Cyan

# Kill any old process on port 8000
$old = (Get-NetTCPConnection -LocalPort 8000 -ErrorAction SilentlyContinue).OwningProcess | Select-Object -Unique
foreach ($p in $old) {
    if ($p -gt 0) { Stop-Process -Id $p -Force -ErrorAction SilentlyContinue }
}

Write-Host "`nStarting CropDesk Server on http://localhost:8000 ..." -ForegroundColor Yellow
$cmd = "`$host.UI.RawUI.WindowTitle='CropDesk Server'; Set-Location '$Backend'; python -m uvicorn cropdesk_api.main:app --host 127.0.0.1 --port 8000"
Start-Process powershell -ArgumentList "-NoExit", "-Command", $cmd

Start-Sleep -Seconds 3
Start-Process "http://localhost:8000"

Write-Host ""
Write-Host "  CropDesk UI & API : http://localhost:8000" -ForegroundColor Green
Write-Host "  API Swagger Docs  : http://localhost:8000/docs" -ForegroundColor White
Write-Host ""
