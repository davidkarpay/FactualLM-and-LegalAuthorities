# Sample Case Example

This directory contains a sample case configuration that demonstrates the FactualLM Case Template system.

## Case Details

- **Case Name**: State v. Sample
- **Case Number**: SAMPLE001
- **Client**: SAMPLE, CLIENT
- **Jurisdiction**: Florida
- **Charges**: Grand Theft in the Third Degree (F3)

## Deployment Example

To deploy this sample case:

```bash
# Using the CLI tool
factuallm-template create \
  --case-name "State v. Sample" \
  --case-number "SAMPLE001" \
  --client-name "SAMPLE, CLIENT" \
  --jurisdiction "Florida" \
  --court-county "Example County" \
  --output-dir "./sample_deployment"
```

Or using the configuration file:

```bash
# Create from JSON configuration
python -c "
import json
from pathlib import Path
from src.generators.case_configurator import CaseConfigurator

with open('examples/sample-case/case-info.json', 'r') as f:
    case_data = json.load(f)

configurator = CaseConfigurator()
configurator.deploy_case(case_data, Path('./sample_deployment'))
"
```

## Expected Output Structure

After deployment, you should see:

```
sample_deployment/
├── README.md                  # Case-specific README
├── case-config.json          # Complete case configuration
├── factuallm/                # FactualLM application (cloned)
│   ├── .env                  # Generated environment config
│   ├── backend/              # FastAPI backend
│   ├── frontend/             # React frontend
│   └── ...                   # Other FactualLM files
├── docs/                     # Document directories
│   ├── STATE_DISCOVERY/      # Prosecution discovery
│   ├── INVESTIGATION/        # Investigation materials
│   └── DEFENSE_INTERNAL/     # Defense internal docs
├── timeline/                 # Timeline visualization
│   ├── events.csv           # Timeline events data
│   └── index.html           # Timeline viewer (if created)
└── scripts/                  # Ingestion scripts
    ├── ingest.ps1           # PowerShell ingestion
    └── ingest.sh            # Bash ingestion
```

## Testing the Deployment

1. **Validate structure**:
   ```bash
   factuallm-template validate ./sample_deployment
   ```

2. **Start FactualLM**:
   ```bash
   cd sample_deployment/factuallm
   make dev
   make run
   ```

3. **Add sample documents**:
   - Place test PDFs in `docs/STATE_DISCOVERY/`
   - Place investigation files in `docs/INVESTIGATION/`

4. **Ingest documents**:
   ```bash
   # Windows
   .\scripts\ingest.ps1 -Validate
   
   # Unix
   VALIDATE_API=true ./scripts/ingest.sh
   ```

5. **Verify API**:
   ```bash
   curl "http://127.0.0.1:8000/api/v1/documents"
   ```

## Timeline Data

The sample case includes timeline events demonstrating the progression from initial incident through first appearance. The timeline includes:

- Initial alleged theft incident
- Police report filing
- Arrest warrant issuance
- Client arrest and processing
- First court appearance with bond setting

## Customization

You can modify `case-info.json` to test different case configurations:

- Change case details (name, number, client)
- Add or modify charges
- Adjust timeline events
- Update court information

This provides a realistic example of how the template system handles various case scenarios.