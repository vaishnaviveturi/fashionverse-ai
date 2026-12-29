# FASHIONVERSE AI — Local Development Launcher
# Opens backend (FastAPI on :8000) and frontend (Vite on :5173) in separate windows.

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$BackendDir = Join-Path $Root "backend"
$FrontendDir = Join-Path $Root "frontend"

Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$BackendDir'; python -m uvicorn app.main:app --reload --port 8000"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "`$env:PATH = 'C:\Program Files\nodejs;' + `$env:PATH; cd '$FrontendDir'; npm.cmd run dev"

Write-Host "FASHIONVERSE AI starting:" -ForegroundColor Green
Write-Host "  Backend API : http://127.0.0.1:8000/docs"
Write-Host "  Frontend UI : http://localhost:5173"
