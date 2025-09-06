#!/bin/bash
# FactualLM Document Ingestion Script - {CASE_NAME} ({CASE_NUMBER})
# Generated: {DEPLOY_DATE}

set -euo pipefail

# Configuration
API_URL="${1:-http://127.0.0.1:8000}"
VALIDATE_API="${VALIDATE_API:-false}"

# Script directory and case root
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CASE_ROOT="$(dirname "$SCRIPT_DIR")"
DOCS_DIR="$CASE_ROOT/docs"

echo "FactualLM Document Ingestion - {CASE_NAME}"
echo "Case Number: {CASE_NUMBER}"
echo "API URL: $API_URL"
echo ""

# Supported file extensions
ALLOWED_EXTENSIONS=("pdf" "docx" "xlsx" "txt" "csv")

# Document source folders
SOURCE_FOLDERS=("STATE_DISCOVERY" "INVESTIGATION" "DEFENSE_INTERNAL")

# Function to check if file extension is allowed
is_allowed_extension() {
    local file="$1"
    local extension="${file##*.}"
    extension="${extension,,}" # Convert to lowercase
    
    for allowed in "${ALLOWED_EXTENSIONS[@]}"; do
        if [[ "$extension" == "$allowed" ]]; then
            return 0
        fi
    done
    return 1
}

# Validate API is running if requested
if [[ "$VALIDATE_API" == "true" ]]; then
    echo "Validating API connection..."
    if curl -s --fail --connect-timeout 10 "$API_URL/api/v1/health" > /dev/null; then
        echo "✓ API is responding"
    else
        echo "✗ API is not responding at $API_URL"
        echo "Please ensure FactualLM is running: cd factuallm && make run"
        exit 1
    fi
    echo ""
fi

total_files=0
success_count=0
error_count=0

for folder in "${SOURCE_FOLDERS[@]}"; do
    source_path="$DOCS_DIR/$folder"
    
    if [[ ! -d "$source_path" ]]; then
        echo "Skipping $folder (directory not found)"
        continue
    fi
    
    echo "Processing $folder..."
    
    # Find all files recursively
    file_count=0
    while IFS= read -r -d '' file; do
        if is_allowed_extension "$file"; then
            ((total_files++))
            ((file_count++))
            
            relative_path="${file#$source_path/}"
            echo "  Uploading: $relative_path"
            
            if curl -s -X POST \
                "$API_URL/api/v1/ingest" \
                -H "Content-Type: multipart/form-data" \
                -F "file=@$file" \
                -F "source_type=$folder" \
                > /dev/null; then
                ((success_count++))
                echo "    ✓ Success"
            else
                ((error_count++))
                echo "    ✗ Failed"
            fi
        fi
    done < <(find "$source_path" -type f -print0 2>/dev/null || true)
    
    if [[ $file_count -eq 0 ]]; then
        echo "  No supported files found in $folder"
    fi
done

echo ""
echo "Ingestion Summary:"
echo "  Total files processed: $total_files"
echo "  Successful uploads: $success_count"
echo "  Failed uploads: $error_count"

if [[ $error_count -gt 0 ]]; then
    echo ""
    echo "Some files failed to upload. Check the API logs for details."
    exit 1
fi

echo ""
echo "Document ingestion completed successfully!"
echo "You can now query documents at: $API_URL/docs"