param(
    [switch]$NoReload
)

# Starts the FastAPI backend and the SvelteKit dev server in two windows.
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$backend = Join-Path $root "backend"
$frontend = Join-Path $root "frontend"
$python = Join-Path $backend ".venv\Scripts\python.exe"

if (-not (Test-Path $python)) {
    Write-Host "Membuat virtualenv backend..."
    py -3.12 -m venv (Join-Path $backend ".venv")
    & $python -m pip install --upgrade pip
    & $python -m pip install -r (Join-Path $backend "requirements.txt")
}

$envFile = Join-Path $backend ".env"
if (-not (Test-Path $envFile)) {
    Copy-Item (Join-Path $backend ".env.example") $envFile
    Write-Host "Membuat backend/.env dari contoh (ganti SECRET_KEY untuk produksi)."
}

if (-not (Test-Path (Join-Path $frontend "node_modules"))) {
    Write-Host "Menginstal dependency frontend..."
    Push-Location $frontend
    npm install
    Pop-Location
}

$reload = if ($NoReload) { @() } else { @("--reload") }

Start-Process -FilePath $python `
    -ArgumentList (@("-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000") + $reload) `
    -WorkingDirectory $backend

Start-Process -FilePath "npm.cmd" -ArgumentList @("run", "dev") -WorkingDirectory $frontend

Write-Host ""
Write-Host "Backend : http://127.0.0.1:8000  (dokumentasi: /api/docs)"
Write-Host "Frontend: http://localhost:5173"
