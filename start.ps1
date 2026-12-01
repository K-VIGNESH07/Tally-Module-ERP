$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

Write-Host "=== Starting TallyModular ERP ===" -ForegroundColor Cyan

# Load .env if present
if (Test-Path "$Root\.env") {
    Get-Content "$Root\.env" | ForEach-Object {
        if ($_ -match "^\s*([^#][^=]+)=(.*)$") {
            [Environment]::SetEnvironmentVariable($matches[1].Trim(), $matches[2].Trim(), "Process")
        }
    }
}

$BackendHost = if ($env:BACKEND_HOST) { $env:BACKEND_HOST } else { "0.0.0.0" }
$BackendPort = if ($env:BACKEND_PORT) { $env:BACKEND_PORT } else { "8000" }
$FrontendHost = if ($env:FRONTEND_HOST) { $env:FRONTEND_HOST } else { "0.0.0.0" }
$FrontendPort = if ($env:FRONTEND_PORT) { $env:FRONTEND_PORT } else { "5173" }

# Ensure backend venv & migrations
if (-not (Test-Path "$Root\backend\.venv\Scripts\python.exe")) {
    Write-Host "Creating Python virtual environment..." -ForegroundColor Yellow
    python -m venv "$Root\backend\.venv"
    & "$Root\backend\.venv\Scripts\pip.exe" install -r "$Root\backend\requirements.txt"
}

Write-Host "Running Alembic database migrations..." -ForegroundColor Cyan
Push-Location "$Root\backend"
& "$Root\backend\.venv\Scripts\alembic.exe" upgrade head
Pop-Location

# Ensure frontend packages
if (-not (Test-Path "$Root\frontend\node_modules")) {
    Write-Host "Installing frontend packages..." -ForegroundColor Yellow
    Push-Location "$Root\frontend"
    npm install
    Pop-Location
}

Write-Host "Launching FastAPI Backend on http://${BackendHost}:${BackendPort} ..." -ForegroundColor Green
$backendProc = Start-Process -FilePath "$Root\backend\.venv\Scripts\uvicorn.exe" `
    -ArgumentList "app.main:app", "--host", $BackendHost, "--port", $BackendPort `
    -WorkingDirectory "$Root\backend" -PassThru -NoNewWindow

Write-Host "Launching Vite Frontend on http://${FrontendHost}:${FrontendPort} ..." -ForegroundColor Green
$frontendProc = Start-Process -FilePath "npm.cmd" `
    -ArgumentList "run", "dev", "--", "--host", $FrontendHost, "--port", $FrontendPort `
    -WorkingDirectory "$Root\frontend" -PassThru -NoNewWindow

Write-Host ""
Write-Host "Application is running!" -ForegroundColor Cyan
Write-Host "  Local URL:  http://localhost:$FrontendPort"
Write-Host "  API Docs:   http://localhost:$BackendPort/docs"
Write-Host "  Default Admin: admin / Admin@123"
Write-Host "Press Ctrl+C to stop both servers."

try {
    Wait-Process -Id $backendProc.Id, $frontendProc.Id
} finally {
    if (-not $backendProc.HasExited) { Stop-Process -Id $backendProc.Id -Force -ErrorAction SilentlyContinue }
    if (-not $frontendProc.HasExited) { Stop-Process -Id $frontendProc.Id -Force -ErrorAction SilentlyContinue }
}
