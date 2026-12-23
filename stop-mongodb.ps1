# MongoDB Stop Script for Windows
# This script stops the MongoDB server gracefully

Write-Host "Stopping MongoDB server..." -ForegroundColor Yellow

# Check if MongoDB is running
$mongoProcess = Get-Process mongod -ErrorAction SilentlyContinue
if (!$mongoProcess) {
    Write-Host "MongoDB is not running" -ForegroundColor Gray
    exit 0
}

Write-Host "Found MongoDB process (PID: $($mongoProcess.Id))" -ForegroundColor Cyan

# Stop MongoDB gracefully
try {
    Stop-Process -Name mongod -Force
    Write-Host "✓ MongoDB stopped successfully" -ForegroundColor Green
} catch {
    Write-Host "✗ Failed to stop MongoDB: $_" -ForegroundColor Red
    exit 1
}
