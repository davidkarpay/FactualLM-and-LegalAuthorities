#!/usr/bin/env pwsh
# FactualLM Document Ingestion Script - {CASE_NAME} ({CASE_NUMBER})
# Generated: {DEPLOY_DATE}

Param(
    [string]$ApiUrl = "http://127.0.0.1:8000",
    [switch]$Validate = $false
)

$ErrorActionPreference = "Stop"

# Script directory and case root
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$caseRoot = Split-Path -Parent $scriptDir
$docsDir = Join-Path $caseRoot "docs"

Write-Host "FactualLM Document Ingestion - {CASE_NAME}" -ForegroundColor Green
Write-Host "Case Number: {CASE_NUMBER}" -ForegroundColor Cyan
Write-Host "API URL: $ApiUrl" -ForegroundColor Cyan
Write-Host ""

# Supported file extensions
$allowedExtensions = @(".pdf", ".docx", ".xlsx", ".txt", ".csv")

# Document source folders
$sourceFolders = @("STATE_DISCOVERY", "INVESTIGATION", "DEFENSE_INTERNAL")

# Validate API is running if requested
if ($Validate) {
    Write-Host "Validating API connection..." -ForegroundColor Yellow
    try {
        $response = Invoke-RestMethod -Uri "$ApiUrl/api/v1/health" -Method GET -TimeoutSec 10
        Write-Host "✓ API is responding" -ForegroundColor Green
    }
    catch {
        Write-Host "✗ API is not responding at $ApiUrl" -ForegroundColor Red
        Write-Host "Please ensure FactualLM is running: cd factuallm && make run" -ForegroundColor Yellow
        exit 1
    }
    Write-Host ""
}

$totalFiles = 0
$successCount = 0
$errorCount = 0

foreach ($folder in $sourceFolders) {
    $sourcePath = Join-Path $docsDir $folder
    
    if (-Not (Test-Path $sourcePath)) {
        Write-Host "Skipping $folder (directory not found)" -ForegroundColor Yellow
        continue
    }
    
    Write-Host "Processing $folder..." -ForegroundColor Cyan
    
    $files = Get-ChildItem -Path $sourcePath -File -Recurse | 
        Where-Object { $allowedExtensions -contains $_.Extension.ToLower() }
    
    if ($files.Count -eq 0) {
        Write-Host "  No supported files found in $folder" -ForegroundColor Yellow
        continue
    }
    
    foreach ($file in $files) {
        $totalFiles++
        $relativePath = $file.FullName.Substring($sourcePath.Length + 1)
        
        Write-Host "  Uploading: $relativePath" -ForegroundColor White
        
        try {
            # Use curl for reliable multipart upload
            $curlArgs = @(
                "-s", "-X", "POST",
                "$ApiUrl/api/v1/ingest",
                "-H", "Content-Type: multipart/form-data",
                "-F", "file=@`"$($file.FullName)`"",
                "-F", "source_type=$folder"
            )
            
            $result = & curl.exe @curlArgs 2>&1
            
            if ($LASTEXITCODE -eq 0) {
                $successCount++
                Write-Host "    ✓ Success" -ForegroundColor Green
            } else {
                $errorCount++
                Write-Host "    ✗ Failed: $result" -ForegroundColor Red
            }
        }
        catch {
            $errorCount++
            Write-Host "    ✗ Error: $($_.Exception.Message)" -ForegroundColor Red
        }
    }
}

Write-Host ""
Write-Host "Ingestion Summary:" -ForegroundColor Green
Write-Host "  Total files processed: $totalFiles"
Write-Host "  Successful uploads: $successCount" -ForegroundColor Green
Write-Host "  Failed uploads: $errorCount" -ForegroundColor $(if ($errorCount -eq 0) { "Green" } else { "Red" })

if ($errorCount -gt 0) {
    Write-Host ""
    Write-Host "Some files failed to upload. Check the API logs for details." -ForegroundColor Yellow
    exit 1
}

Write-Host ""
Write-Host "Document ingestion completed successfully!" -ForegroundColor Green
Write-Host "You can now query documents at: $ApiUrl/docs" -ForegroundColor Cyan