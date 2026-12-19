# NIRIKSHAK Local Dev Launcher (Windows PowerShell)
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Write-Host "Starting NIRIKSHAK Backend (FastAPI on :8000)..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$root\backend'; .\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000"
Start-Sleep -Seconds 2
Write-Host "Starting NIRIKSHAK Frontend (Vite on :5173)..." -ForegroundColor Green
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$root\frontend'; npm run dev"
Write-Host "Open http://localhost:5173 in your browser. API docs: http://localhost:8000/docs" -ForegroundColor Yellow
