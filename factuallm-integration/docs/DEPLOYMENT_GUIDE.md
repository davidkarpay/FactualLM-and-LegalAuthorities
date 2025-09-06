# FactualLM Case Template - Deployment Guide

This guide walks you through deploying FactualLM for a new legal case using the template system.

## Prerequisites

Before deploying a case, ensure you have the following installed:

### Required Software

- **Python 3.9+**: For running the template system
- **Node.js 18+**: For FactualLM frontend
- **Git**: For repository cloning
- **curl**: For document ingestion (available on most systems)

### Optional Software

- **Make**: Simplifies FactualLM commands (can use manual alternatives)
- **Docker**: For containerized deployment
- **PostgreSQL**: For production databases (SQLite used by default)

## Installation

### Option 1: Install from PyPI (Recommended)
```bash
pip install factuallm-case-template
```

### Option 2: Install from Source
```bash
git clone https://github.com/davidkarpay/FactualLM-CaseTemplate.git
cd FactualLM-CaseTemplate
pip install -r requirements.txt
```

## Quick Deployment

### 1. Create a New Case

```bash
factuallm-template create \
  --case-name "State v. Smith" \
  --case-number "24CF001234" \
  --client-name "SMITH, JOHN" \
  --jurisdiction "Florida" \
  --court-county "Palm Beach" \
  --output-dir "/cases/SMITH_JOHN_24CF001234"
```

### 2. Navigate to Case Directory

```bash
cd "/cases/SMITH_JOHN_24CF001234"
```

### 3. Set Up FactualLM

```bash
cd factuallm
make dev    # Install dependencies
make run    # Start backend (http://127.0.0.1:8000)
```

In a new terminal:
```bash
cd factuallm
make run-frontend    # Start frontend (http://localhost:5173)
```

### 4. Add Documents

Place your case documents in the appropriate directories:
- `docs/STATE_DISCOVERY/` - Prosecution discovery documents
- `docs/INVESTIGATION/` - Investigation materials
- `docs/DEFENSE_INTERNAL/` - Internal defense documents

### 5. Ingest Documents

#### Windows (PowerShell)
```powershell
.\scripts\ingest.ps1 -Validate
```

#### macOS/Linux (Bash)
```bash
VALIDATE_API=true ./scripts/ingest.sh
```

### 6. Verify Deployment

```bash
curl "http://127.0.0.1:8000/api/v1/documents"
curl "http://127.0.0.1:8000/api/v1/passages?q=defendant&limit=10"
```

## Advanced Configuration

### Custom Template Variables

You can customize the deployment by modifying the generated `case-config.json`:

```json
{
  "case": {
    "name": "State v. Smith",
    "number": "24CF001234",
    "client": {
      "name": "SMITH, JOHN",
      "first": "JOHN",
      "last": "SMITH"
    },
    "court": {
      "jurisdiction": "Florida",
      "system": "Circuit Court",
      "county": "Palm Beach"
    },
    "charges": [
      {
        "statute": "812.014(2)(a)",
        "description": "Grand Theft in the Third Degree",
        "degree": "F3"
      }
    ]
  }
}
```

### Database Configuration

#### SQLite (Default)
No additional configuration needed. Database file is created automatically.

#### PostgreSQL (Production)
1. Install PostgreSQL
2. Create database: `createdb factuallm_casename`
3. Update `.env` in the `factuallm/` directory:
   ```bash
   DATABASE_URL=postgresql://user:pass@localhost/factuallm_casename
   ```

### Environment Variables

Key environment variables in `factuallm/.env`:

| Variable | Default | Description |
|----------|---------|-------------|
| `API_HOST` | 127.0.0.1 | API bind address |
| `API_PORT` | 8000 | API port |
| `DATABASE_URL` | sqlite://... | Database connection |
| `ENABLE_OCR` | false | Enable OCR processing |
| `ENABLE_LLM` | false | Enable LLM features |
| `CHUNK_SIZE` | 1000 | Document chunk size |

## Document Management

### Supported File Types

- **PDF**: Text extraction with OCR fallback
- **DOCX**: Microsoft Word documents
- **XLSX**: Excel spreadsheets
- **TXT**: Plain text files
- **CSV**: Comma-separated values

### Document Categories

Documents are organized by source type:

1. **STATE_DISCOVERY**: Prosecution-provided discovery
   - Police reports
   - Witness statements
   - Evidence inventories
   - Expert reports

2. **INVESTIGATION**: Defense investigation materials
   - Private investigator reports
   - Defense witness statements
   - Scene photographs
   - Expert evaluations

3. **DEFENSE_INTERNAL**: Internal defense documents
   - Client interview notes
   - Strategy memos
   - Legal research
   - Case timelines

### Batch Processing

For large document sets:

```bash
# PowerShell - Process with progress
Get-ChildItem -Path "docs\" -Recurse -File | ForEach-Object {
    Write-Host "Processing: $($_.Name)"
    # Processing logic here
}

# Bash - Parallel processing
find docs/ -name "*.pdf" -print0 | xargs -0 -P 4 -I {} echo "Processing: {}"
```

## Timeline Management

### Timeline Structure

The timeline system uses CSV format with these key fields:

- `id`: Unique event identifier
- `datetime_start`: Event start time (ISO 8601)
- `title`: Brief event description
- `description`: Detailed description
- `lane`: Visual grouping (e.g., "Police Action", "Court Proceedings")
- `status`: Event status (alleged, confirmed, disputed)
- `sources`: Source document references

### Example Timeline Entry

```csv
id,datetime_start,title,description,lane,status,sources
evt:001,2023-04-12T14:00:00-04:00,Victim Interview,Recorded statement from victim,Investigation,confirmed,"[""doc:victim_statement.pdf""]"
```

### Timeline Visualization

1. Edit `timeline/events.csv`
2. Open `timeline/index.html` in browser
3. Export visualization to PDF

For offline use, download Mermaid and Papaparse libraries locally.

## Troubleshooting

### Common Issues

#### 1. API Not Starting
```bash
# Check Python version
python --version

# Check port availability
netstat -an | grep 8000

# Check logs
cd factuallm
tail -f logs/app.log
```

#### 2. Document Ingestion Fails
```bash
# Verify API connectivity
curl -I http://127.0.0.1:8000/api/v1/health

# Check file permissions
ls -la docs/STATE_DISCOVERY/

# Test single file upload
curl -X POST "http://127.0.0.1:8000/api/v1/ingest" \
  -F "file=@path/to/document.pdf" \
  -F "source_type=STATE_DISCOVERY"
```

#### 3. Database Connection Errors
```bash
# SQLite: Check database file permissions
ls -la factuallm/*.db

# PostgreSQL: Test connection
psql -h localhost -U username -d database_name -c "SELECT 1;"
```

### Performance Optimization

#### Large Document Sets
- Use SSD storage for database
- Increase `CHUNK_SIZE` for large documents
- Enable parallel processing in ingestion scripts

#### Memory Usage
- Monitor with `htop` or Task Manager
- Adjust `MAX_CONNECTIONS` in `.env`
- Use database connection pooling

## Security Considerations

### Data Protection
- Store case directories on encrypted drives
- Use strong database passwords
- Regularly backup case data
- Restrict network access in production

### API Security
- Change default secret keys in production
- Use HTTPS for network deployment
- Implement proper authentication
- Monitor access logs

## Backup and Recovery

### Automated Backup
```bash
#!/bin/bash
# backup-case.sh
CASE_DIR="/cases/SMITH_JOHN_24CF001234"
BACKUP_DIR="/backups/$(date +%Y%m%d)"

mkdir -p "$BACKUP_DIR"
tar -czf "$BACKUP_DIR/case-backup.tar.gz" -C "$CASE_DIR" .
```

### Recovery Process
1. Extract backup archive
2. Restore database from backup
3. Verify document integrity
4. Restart FactualLM services

## Production Deployment

### Docker Deployment
```bash
# In case directory
cd factuallm
docker-compose up -d

# Verify services
docker-compose ps
docker-compose logs -f
```

### System Service (Linux)
```ini
# /etc/systemd/system/factuallm-case.service
[Unit]
Description=FactualLM Case Service
After=network.target

[Service]
Type=simple
User=factuallm
WorkingDirectory=/cases/SMITH_JOHN_24CF001234/factuallm
ExecStart=/usr/bin/make run
Restart=always

[Install]
WantedBy=multi-user.target
```

## Support and Resources

- **Documentation**: Check the `factuallm/docs/` directory
- **Issues**: Report at GitHub repository
- **Community**: FactualLM Discord/Slack
- **Updates**: Monitor repository releases