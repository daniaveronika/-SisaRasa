$ErrorActionPreference = "Stop"

Set-Location $PSScriptRoot

$processes = @()

# ==========================================
# CHECK PORTS
# ==========================================

foreach ($port in @(3000, 3101, 8501)) {

    $used = Get-NetTCPConnection `
        -LocalPort $port `
        -State Listen `
        -ErrorAction SilentlyContinue

    if ($used) {

        Write-Host "Port $port sedang digunakan." -ForegroundColor Red

        Write-Host "Matikan server lama terlebih dahulu."

        exit 1

    }

}

try {

    Clear-Host

    Write-Host "==================================" -ForegroundColor Green
    Write-Host "     SISARASA CASHIER SYSTEM" -ForegroundColor Green
    Write-Host "==================================" -ForegroundColor Green

    # ======================================
    # START NODE.JS BACKEND
    # ======================================

    Write-Host "Menjalankan backend Node.js..."

    $backend = Start-Process `
        -FilePath "node" `
        -ArgumentList "backend/kasir/dashboard-server.js" `
        -WorkingDirectory $PSScriptRoot `
        -NoNewWindow `
        -PassThru

    $processes += $backend

    # ======================================
    # START GATEWAY
    # ======================================

    Write-Host "Menjalankan reverse proxy..."

    $gateway = Start-Process `
        -FilePath "node" `
        -ArgumentList "backend/kasir/gateway.js" `
        -WorkingDirectory $PSScriptRoot `
        -NoNewWindow `
        -PassThru

    $processes += $gateway

    # ======================================
    # START STREAMLIT
    # ======================================

    Write-Host "Menjalankan Dashboard Streamlit..."

    $env:SISARASA_API_URL = "http://localhost:3000"
    $env:DASHBOARD_PORT = "3101"

    $streamlit = Start-Process `
        -FilePath "python" `
        -ArgumentList @(
            "-m",
            "streamlit",
            "run",
            "frontend/kasir/dashboard.py",
            "--server.address=127.0.0.1",
            "--server.port=8501",
            "--server.baseUrlPath=dashboard",
            "--server.headless=true",
            "--browser.serverAddress=localhost",
            "--browser.serverPort=3000"
        ) `
        -WorkingDirectory $PSScriptRoot `
        -NoNewWindow `
        -PassThru

    $processes += $streamlit

    # ======================================
    # WAIT UNTIL READY
    # ======================================

    $ready = $false

    for ($i = 0; $i -lt 30; $i++) {

        try {

            Invoke-WebRequest `
                -Uri "http://localhost:3000/dashboard/_stcore/health" `
                -UseBasicParsing `
                -TimeoutSec 2 | Out-Null

            Invoke-WebRequest `
                -Uri "http://localhost:3000/api/kasir/voucher" `
                -UseBasicParsing `
                -TimeoutSec 2 | Out-Null

            $ready = $true

            break

        } catch {

            Start-Sleep -Seconds 1

        }

    }

    if (-not $ready) {

        throw "Server gagal dimuat. Periksa pesan error."

    }

    # ======================================
    # OPEN WEBSITE
    # ======================================

    Write-Host ""
    Write-Host "Semua server berjalan!" -ForegroundColor Green

    Write-Host "http://localhost:3000" -ForegroundColor Cyan

    Start-Process "http://localhost:3000"

    Wait-Process -Id $gateway.Id

} finally {

    foreach ($process in $processes) {

        Stop-Process `
            -Id $process.Id `
            -ErrorAction SilentlyContinue

    }

    Write-Host "SisaRasa server dihentikan."

}