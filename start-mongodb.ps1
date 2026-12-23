# MongoDB Startup Script for Windows
# This script starts MongoDB server in the background

Write-Host "Starting MongoDB server..." -ForegroundColor Green

# Ensure data directory exists
$dataPath = "C:\data\db"
if (!(Test-Path $dataPath)) {
    Write-Host "Creating MongoDB data directory: $dataPath" -ForegroundColor Yellow
    New-Item -ItemType Directory -Path $dataPath -Force | Out-Null
}

# Check if MongoDB is already running
$mongoProcess = Get-Process mongod -ErrorAction SilentlyContinue
if ($mongoProcess) {
    Write-Host "MongoDB is already running (PID: $($mongoProcess.Id))" -ForegroundColor Yellow
    exit 0
}

# Start MongoDB in a new window
Write-Host "Launching MongoDB server..." -ForegroundColor Cyan
Start-Process mongod -ArgumentList "--dbpath", $dataPath -WindowStyle Minimized

# Wait for MongoDB to start
Write-Host "Waiting for MongoDB to start..." -ForegroundColor Cyan
Start-Sleep -Seconds 3

# Verify MongoDB is running
$mongoProcess = Get-Process mongod -ErrorAction SilentlyContinue
if ($mongoProcess) {
    Write-Host "✓ MongoDB started successfully (PID: $($mongoProcess.Id))" -ForegroundColor Green
    Write-Host "  Database path: $dataPath" -ForegroundColor Gray
    Write-Host "  Connection: mongodb://localhost:27017" -ForegroundColor Gray
} else {
    Write-Host "✗ Failed to start MongoDB" -ForegroundColor Red
    exit 1
}
