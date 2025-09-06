# Template Usage Guide

This guide explains how to create, modify, and use templates in the FactualLM Case Template system.

## Template System Overview

The template system uses Jinja2 templating engine to generate case-specific configurations and files from parameterized templates. Templates contain placeholder variables that are substituted with actual case data during deployment.

## Template Structure

### Directory Layout

```
templates/
├── config/                    # Configuration templates
│   ├── case-config.template.json
│   ├── .env.template
│   └── processing-config.template.json
├── documents/                 # Document templates
│   ├── README.template.md
│   └── timeline-events.template.csv
└── scripts/                   # Script templates
    ├── ingest.ps1
    └── ingest.sh
```

### Template Variables

All templates support these standard variables:

#### Case Information
- `{CASE_NAME}` - Full case name (e.g., "State v. Smith")
- `{CASE_NUMBER}` - Court case number (e.g., "24CF001234")
- `{CLIENT_NAME}` - Full client name (e.g., "SMITH, JOHN")
- `{CLIENT_FIRST}` - Client first name (e.g., "JOHN")
- `{CLIENT_LAST}` - Client last name (e.g., "SMITH")

#### Court Information
- `{JURISDICTION}` - Court jurisdiction (e.g., "Florida")
- `{COURT_SYSTEM}` - Court system (e.g., "Circuit Court")
- `{COURT_COUNTY}` - Court county (e.g., "Palm Beach")
- `{COURT_ADDRESS}` - Court address

#### Deployment Metadata
- `{DEPLOY_DATE}` - Deployment date (YYYY-MM-DD format)
- `{DEPLOY_TIMESTAMP}` - Unix timestamp
- `{DEPLOY_USER}` - User who performed deployment
- `{TEMPLATE_VERSION}` - Template system version

#### Security
- `{SECRET_KEY}` - Generated secret key for FactualLM
- `{ADMIN_SECRET_KEY}` - Generated admin secret key

## Creating Templates

### Basic Template Syntax

Templates use Jinja2 syntax for variable substitution:

```jinja2
# Simple variable substitution
Case Name: {CASE_NAME}
Client: {CLIENT_NAME}

# Conditional content
{% if COURT_COUNTY %}
Court County: {COURT_COUNTY}
{% endif %}

# Loops (for complex data structures)
{% for charge in charges %}
- {charge.statute}: {charge.description}
{% endfor %}
```

### Configuration Template Example

`templates/config/case-config.template.json`:

```json
{
  "case": {
    "name": "{CASE_NAME}",
    "number": "{CASE_NUMBER}",
    "client": {
      "name": "{CLIENT_NAME}",
      "first": "{CLIENT_FIRST}",
      "last": "{CLIENT_LAST}"
    },
    "court": {
      "jurisdiction": "{JURISDICTION}",
      "county": "{COURT_COUNTY}"
    }
  },
  "deployment": {
    "date": "{DEPLOY_DATE}",
    "version": "{TEMPLATE_VERSION}"
  }
}
```

### Document Template Example

`templates/documents/README.template.md`:

```markdown
# FactualLM — {CASE_NAME}

**Case Number:** {CASE_NUMBER}  
**Client:** {CLIENT_NAME}  
**Jurisdiction:** {JURISDICTION}  
**Deployed:** {DEPLOY_DATE}  

## Case Overview

This FactualLM instance is configured for {CASE_NAME}, representing {CLIENT_NAME} in the {JURISDICTION} court system.

## Quick Start

```bash
cd factuallm
make dev && make run
```

Visit http://127.0.0.1:8000 to access the FactualLM interface.
```

### Script Template Example

`templates/scripts/ingest.ps1`:

```powershell
#!/usr/bin/env pwsh
# Document Ingestion Script for {CASE_NAME}
# Generated: {DEPLOY_DATE}

Param(
    [string]$ApiUrl = "http://127.0.0.1:8000"
)

Write-Host "Ingesting documents for {CASE_NAME}" -ForegroundColor Green
Write-Host "Case Number: {CASE_NUMBER}" -ForegroundColor Cyan

# Script logic here...
```

## Modifying Existing Templates

### Adding New Variables

1. **Update the configurator** (`src/generators/case_configurator.py`):

```python
def generate_case_config(self, case_data: Dict[str, Any]) -> Dict[str, Any]:
    config = {
        # ... existing variables ...
        "PROSECUTOR_NAME": case_data.get("prosecutor_name", ""),
        "DEFENSE_ATTORNEY": case_data.get("defense_attorney", ""),
    }
    return config
```

2. **Use variables in templates**:

```jinja2
Prosecutor: {PROSECUTOR_NAME}
Defense Attorney: {DEFENSE_ATTORNEY}
```

3. **Update CLI interface** (`src/cli.py`):

```python
@click.option("--prosecutor-name", help="Prosecutor name")
@click.option("--defense-attorney", help="Defense attorney name")
def create(prosecutor_name: str, defense_attorney: str, ...):
    case_data = {
        # ... existing data ...
        "prosecutor_name": prosecutor_name,
        "defense_attorney": defense_attorney,
    }
```

### Conditional Content

Use Jinja2 conditionals for optional content:

```jinja2
{% if COURT_COUNTY %}
## Court Location
{COURT_COUNTY} County Court
{% endif %}

{% if charges %}
## Charges
{% for charge in charges %}
- {charge.statute}: {charge.description}
{% endfor %}
{% endif %}
```

### Complex Data Structures

For complex case data, use nested structures:

```json
{
  "case": {
    "parties": {
      "prosecution": {
        "attorney": "{PROSECUTOR_NAME}",
        "office": "{PROSECUTOR_OFFICE}"
      },
      "defense": {
        "attorney": "{DEFENSE_ATTORNEY}",
        "firm": "{DEFENSE_FIRM}"
      }
    },
    "timeline": {
      "filed": "{FILED_DATE}",
      "arraignment": "{ARRAIGNMENT_DATE}",
      "trial": "{TRIAL_DATE}"
    }
  }
}
```

## Creating Custom Templates

### Step 1: Create Template File

```bash
# Create new template
mkdir -p templates/custom
cat > templates/custom/motion.template.md << 'EOF'
# Motion Template for {CASE_NAME}

IN THE {COURT_SYSTEM} IN AND FOR {COURT_COUNTY} COUNTY, {JURISDICTION}

CASE NO: {CASE_NUMBER}

STATE OF {JURISDICTION}
vs.
{CLIENT_NAME}

## MOTION FOR [RELIEF SOUGHT]

TO THE HONORABLE COURT:

This motion is filed on behalf of {CLIENT_NAME} in the above-styled case.

Respectfully submitted,
{DEFENSE_ATTORNEY}
Florida Bar No. {BAR_NUMBER}

EOF
```

### Step 2: Register Template in Code

```python
# In case_configurator.py
def generate_motion_template(self, case_config: Dict[str, Any], motion_type: str) -> str:
    template_name = f"custom/motion.template.md"
    motion_config = {
        **case_config,
        "MOTION_TYPE": motion_type,
        "BAR_NUMBER": case_config.get("DEFENSE_BAR_NUMBER", "")
    }
    return self.render_template(template_name, motion_config)
```

### Step 3: Add CLI Command

```python
@cli.command()
@click.argument("case_dir", type=click.Path(exists=True))
@click.option("--motion-type", required=True, help="Type of motion")
@click.option("--output-file", help="Output file path")
def generate_motion(case_dir: str, motion_type: str, output_file: str):
    """Generate a motion template for the case."""
    # Implementation here...
```

## Template Validation

### Syntax Validation

Validate template syntax before deployment:

```python
from jinja2 import Environment, meta

def validate_template_syntax(template_content: str) -> Dict[str, Any]:
    """Validate Jinja2 template syntax."""
    env = Environment()
    try:
        env.parse(template_content)
        return {"valid": True}
    except Exception as e:
        return {"valid": False, "error": str(e)}
```

### Variable Coverage

Ensure all required variables are defined:

```python
def check_template_variables(template_content: str, available_vars: Set[str]) -> Dict[str, Any]:
    """Check if template variables are available."""
    env = Environment()
    ast = env.parse(template_content)
    required_vars = meta.find_undeclared_variables(ast)
    missing_vars = required_vars - available_vars
    
    return {
        "missing_variables": list(missing_vars),
        "all_satisfied": len(missing_vars) == 0
    }
```

## Template Testing

### Unit Tests

Create tests for template rendering:

```python
def test_case_config_template():
    configurator = CaseConfigurator()
    variables = {
        "CASE_NAME": "State v. Test",
        "CASE_NUMBER": "TEST001",
        "CLIENT_NAME": "TEST, CLIENT"
    }
    
    result = configurator.render_template("config/case-config.template.json", variables)
    config = json.loads(result)
    
    assert config["case"]["name"] == "State v. Test"
    assert config["case"]["number"] == "TEST001"
```

### Integration Tests

Test complete template deployment:

```python
def test_full_template_deployment():
    configurator = CaseConfigurator()
    case_data = {
        "case_name": "State v. Integration",
        "case_number": "INT001",
        "client_name": "INTEGRATION, TEST"
    }
    
    with TemporaryDirectory() as temp_dir:
        output_dir = Path(temp_dir) / "test_case"
        result = configurator.deploy_case(case_data, output_dir)
        
        # Validate all files were created
        assert (output_dir / "README.md").exists()
        assert (output_dir / "case-config.json").exists()
        
        # Validate content
        readme_content = (output_dir / "README.md").read_text()
        assert "State v. Integration" in readme_content
```

## Best Practices

### Template Organization

1. **Logical grouping**: Organize templates by purpose (config, documents, scripts)
2. **Consistent naming**: Use descriptive, consistent naming conventions
3. **Version control**: Track template changes in git
4. **Documentation**: Comment complex template logic

### Variable Naming

1. **Consistent format**: Use UPPER_CASE for all variables
2. **Descriptive names**: Make variable purposes clear
3. **Namespacing**: Group related variables (e.g., `COURT_*`, `CLIENT_*`)

### Template Maintenance

1. **Regular updates**: Keep templates in sync with FactualLM updates
2. **Backward compatibility**: Maintain compatibility with existing deployments
3. **Testing**: Test templates with various input combinations
4. **Documentation**: Update documentation when templates change

## Troubleshooting

### Common Template Issues

#### Unsubstituted Variables
**Problem**: Template variables appear in output (e.g., `{CASE_NAME}`)
**Solution**: Ensure variables are defined in case configuration

#### Jinja2 Syntax Errors
**Problem**: Template fails to render
**Solution**: Validate Jinja2 syntax using template parser

#### Missing Files
**Problem**: Generated files are incomplete
**Solution**: Check template file paths and permissions

### Debug Mode

Enable debug mode for verbose template processing:

```python
configurator = CaseConfigurator()
configurator.debug = True  # Enable debug output
result = configurator.deploy_case(case_data, output_dir)
```

## Advanced Features

### Template Inheritance

Use Jinja2 template inheritance for common structures:

```jinja2
<!-- base.template.html -->
<!DOCTYPE html>
<html>
<head>
    <title>{% block title %}FactualLM - {CASE_NAME}{% endblock %}</title>
</head>
<body>
    {% block content %}{% endblock %}
</body>
</html>

<!-- timeline.template.html -->
{% extends "base.template.html" %}

{% block title %}Timeline - {CASE_NAME}{% endblock %}

{% block content %}
<h1>Case Timeline</h1>
<p>Case Number: {CASE_NUMBER}</p>
{% endblock %}
```

### Macros

Create reusable template components:

```jinja2
{% macro case_header() %}
<div class="case-header">
    <h1>{CASE_NAME}</h1>
    <p>Case Number: {CASE_NUMBER}</p>
    <p>Client: {CLIENT_NAME}</p>
</div>
{% endmacro %}

<!-- Use the macro -->
{{ case_header() }}
```

### Custom Filters

Add custom Jinja2 filters:

```python
def format_case_number(value):
    """Format case number with standard formatting."""
    # CF003356AMB -> CF-003356-AMB
    return "-".join([value[:2], value[2:8], value[8:]])

# Register filter
configurator.jinja_env.filters['case_number'] = format_case_number
```

Use in templates:
```jinja2
Formatted Case Number: {{ CASE_NUMBER|case_number }}
```