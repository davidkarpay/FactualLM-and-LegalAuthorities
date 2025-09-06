# FactualLM — {CASE_NAME} ({CASE_NUMBER})

**Client:** {CLIENT_NAME}  
**Jurisdiction:** {JURISDICTION}  
**Deployed:** {DEPLOY_DATE}  

## Quick Start

### Backend
```bash
cd factuallm
make dev
make run   # http://127.0.0.1:8000
```

### Frontend (new terminal)
```bash
cd factuallm
make run-frontend   # http://localhost:5173
```

*If make is unavailable (e.g., Windows without make), see the repo docs for manual venv + uvicorn or use Docker:*

```bash
docker-compose up -d
```

## Document Ingestion

Place files into:
- `docs/STATE_DISCOVERY/`
- `docs/INVESTIGATION/`
- `docs/DEFENSE_INTERNAL/`

Then run:

### Windows
```powershell
.\scripts\ingest.ps1
```

### macOS/Linux
```bash
bash ./scripts/ingest.sh
```

## Verification

```bash
curl "http://127.0.0.1:8000/api/v1/documents"
curl "http://127.0.0.1:8000/api/v1/passages?q=search_term&limit=10"
```

## Timeline

1. Edit `timeline/events.csv`
2. Open `timeline/index.html` in browser
3. Export to PDF as needed

*Note: For strict offline use, download Mermaid and Papaparse libraries and update the script src paths.*

## Case Structure

```
{CASE_NUMBER}/
├── factuallm/              # FactualLM application
│   ├── backend/           # FastAPI backend
│   ├── frontend/          # React frontend
│   └── .env              # Environment configuration
├── docs/                  # Case documents
│   ├── STATE_DISCOVERY/   # Prosecution discovery
│   ├── INVESTIGATION/     # Investigation materials
│   └── DEFENSE_INTERNAL/  # Internal defense docs
├── timeline/              # Timeline visualization
│   ├── events.csv        # Timeline events data
│   └── index.html        # Timeline viewer
└── scripts/               # Utility scripts
    ├── ingest.ps1        # Windows document ingestion
    └── ingest.sh         # Unix document ingestion
```

## Support

- Check FactualLM documentation in `factuallm/docs/`
- Review test suite examples in `factuallm/tests/`
- Consult the [FactualLM repository](https://github.com/davidkarpay/FactualLM) for updates