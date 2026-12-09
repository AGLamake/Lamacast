# HLL Geofences Build Script
# This script bundles the Python application into a standalone EXE

Write-Host "--- Starting Build Process ---" -ForegroundColor Cyan

# 1. Install dependencies
Write-Host "Step 1: Installing dependencies..."
pip install -r requirements.txt

# 2. Clean previous builds
Write-Host "Step 2: Cleaning old build files..."
if (Test-Path "dist") { Remove-Item -Recurse -Force "dist" }
if (Test-Path "build") { Remove-Item -Recurse -Force "build" }

# 3. Running PyInstaller
Write-Host "Step 3: Compiling with PyInstaller..."
pyinstaller --clean hll_geofences.spec

# 4. Success message
if ($LASTEXITCODE -eq 0) {
    Write-Host "`n--- Build Successful! ---" -ForegroundColor Green
    Write-Host "The executable can be found in: dist\HLL_Geofences\HLL_Geofences.exe"
    Write-Host "You can zip the 'dist\HLL_Geofences' folder to distribute it."
} else {
    Write-Host "`n--- Build Failed! ---" -ForegroundColor Red
}

pause
