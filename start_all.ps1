# Sato Digital Clone System Starter (ASCII Version)
# This script uses only ASCII characters to avoid encoding issues in different shells.

Write-Host "========================================================" -ForegroundColor Cyan
Write-Host " Starting Sato Digital Clone System..." -ForegroundColor Cyan
Write-Host "========================================================" -ForegroundColor Cyan

# 1. Start Docker Containers
Write-Host "[1/3] Starting Docker containers..." -ForegroundColor Yellow
docker-compose up -d
if ($LASTEXITCODE -ne 0) {
    Write-Host "[ERROR] Failed to start Docker. Please ensure Docker Desktop is running." -ForegroundColor Red
    Read-Host "Press Enter to exit..."
    exit $LASTEXITCODE
}

# 2. Preparation Wait
Write-Host "[2/3] Waiting for system to be ready (10 seconds)..." -ForegroundColor Yellow
Start-Sleep -Seconds 10

# 3. Launch Web UI
Write-Host "[3/3] Launching Web UI (Streamlit)..." -ForegroundColor Yellow
Write-Host "If the browser doesn't open automatically, please copy the URL displayed." -ForegroundColor Gray

if (Test-Path ".venv\Scripts\python.exe") {
    & ".venv\Scripts\python.exe" -m streamlit run infrastructure\web_ui.py
} else {
    Write-Host "[INFO] Local venv not found. Attempting launch via WSL..." -ForegroundColor Blue
    wsl -d Ubuntu-24.04 bash -c "cd /mnt/c/Users/leoco/.gemini/antigravity/multi-agent-AI && .venv/bin/python3 -m streamlit run infrastructure/web_ui.py --server.address=0.0.0.0"
}

Read-Host "Press Enter to exit..."
