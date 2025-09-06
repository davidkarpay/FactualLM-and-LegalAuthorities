# FactualLM Case Template

A template-driven framework for rapidly deploying FactualLM instances for legal case management. This repository provides standardized templates and automation tools to create consistent, case-specific FactualLM deployments in minutes.

## Overview

FactualLM Case Template transforms the process of setting up FactualLM for new legal cases from a manual, time-intensive task into an automated, standardized workflow. Each case gets its own isolated FactualLM instance with proper configuration and structure.

## Features

- **Rapid Deployment**: Set up a complete FactualLM instance for a new case in under 5 minutes
- **Template-Driven**: Parameterized templates with variable substitution for case-specific data
- **Cross-Platform**: Works on Windows, macOS, and Linux
- **Validation**: Built-in checks to ensure proper deployment and configuration
- **Standardized Structure**: Consistent organization across all cases
- **Git Integration**: Automatic repository setup for each case

## Quick Start

### Installation

```bash
pip install factuallm-case-template
```

### Create a New Case

```bash
factuallm-template create \
  --case-name "State v. Smith" \
  --case-number "24CF001234" \
  --client-name "SMITH, JOHN" \
  --jurisdiction "Florida" \
  --output-dir "/cases/SMITH_JOHN_24CF001234"
```

### Deploy and Validate

```bash
factuallm-template deploy --validate
```

## Repository Structure

```
FactualLM-CaseTemplate/
├── .github/                    # GitHub Actions and templates
├── templates/                  # Template files with variable placeholders
│   ├── config/                # Configuration templates
│   ├── documents/             # Document structure templates
│   └── scripts/               # Deployment and utility scripts
├── src/                       # Core template system
│   ├── generators/            # Case generation tools
│   └── validators/            # Validation and testing tools
├── tests/                     # Test suites
├── docs/                      # Documentation
├── examples/                  # Example deployments
└── requirements.txt           # Python dependencies
```

## Template Variables

The system supports the following template variables:

- `{CASE_NAME}`: Full case name (e.g., "State v. Smith")
- `{CASE_NUMBER}`: Court case number (e.g., "24CF001234")
- `{CLIENT_NAME}`: Client full name (e.g., "SMITH, JOHN")
- `{CLIENT_LAST}`: Client last name (e.g., "SMITH")
- `{CLIENT_FIRST}`: Client first name (e.g., "JOHN")
- `{JURISDICTION}`: Court jurisdiction (e.g., "Florida")
- `{COURT_SYSTEM}`: Court system (e.g., "Circuit Court")
- `{DEPLOY_DATE}`: Deployment date (ISO format)
- `{DEPLOY_TIMESTAMP}`: Unix timestamp of deployment

## Configuration

Case configuration is managed through `case-config.json`:

```json
{
  "case": {
    "name": "State v. {CLIENT_LAST}",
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
    }
  },
  "deployment": {
    "date": "2024-01-15",
    "version": "1.0.0"
  }
}
```

## Documentation

- [Deployment Guide](docs/DEPLOYMENT_GUIDE.md) - Step-by-step deployment instructions
- [Template Usage](docs/TEMPLATE_USAGE.md) - How to create and modify templates
- [API Reference](docs/API_REFERENCE.md) - Python API documentation

## Examples

See the [examples/](examples/) directory for sample case deployments and configurations.

## Contributing

We welcome contributions! Please see our [Contributing Guidelines](.github/CONTRIBUTING.md) for details.

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## Support

- Create an [Issue](https://github.com/davidkarpay/FactualLM-CaseTemplate/issues) for bug reports or feature requests
- Check the [Documentation](docs/) for usage guides
- Review [Examples](examples/) for common use cases