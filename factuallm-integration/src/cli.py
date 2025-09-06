#!/usr/bin/env python3
"""Command-line interface for FactualLM Case Template."""

import click
import json
import sys
from pathlib import Path
from typing import Dict, Any

from generators.case_configurator import CaseConfigurator
from validators.case_validator import CaseValidator


@click.group()
@click.version_option(version="1.0.0", prog_name="factuallm-template")
def cli():
    """FactualLM Case Template - Rapid case deployment system."""
    pass


@cli.command()
@click.option("--case-name", required=True, help="Full case name (e.g., 'State v. Smith')")
@click.option("--case-number", required=True, help="Court case number (e.g., '24CF001234')")
@click.option("--client-name", required=True, help="Client name (e.g., 'SMITH, JOHN')")
@click.option("--jurisdiction", default="Florida", help="Court jurisdiction")
@click.option("--court-system", default="Circuit Court", help="Court system")
@click.option("--court-county", default="", help="Court county")
@click.option("--output-dir", required=True, type=click.Path(), help="Output directory for case")
@click.option("--repo-url", default="https://github.com/davidkarpay/FactualLM.git", help="FactualLM repository URL")
@click.option("--validate/--no-validate", default=True, help="Validate deployment after creation")
def create(case_name: str, case_number: str, client_name: str, jurisdiction: str, 
           court_system: str, court_county: str, output_dir: str, repo_url: str, validate: bool):
    """Create a new FactualLM case from template."""
    
    click.echo(f"Creating case: {case_name}")
    click.echo(f"Case number: {case_number}")
    click.echo(f"Client: {client_name}")
    click.echo(f"Output directory: {output_dir}")
    click.echo("")
    
    # Prepare case data
    case_data = {
        "case_name": case_name,
        "case_number": case_number,
        "client_name": client_name,
        "jurisdiction": jurisdiction,
        "court_system": court_system,
        "court_county": court_county,
        "repo_url": repo_url
    }
    
    try:
        # Initialize configurator
        configurator = CaseConfigurator()
        
        # Deploy case
        output_path = Path(output_dir)
        case_config = configurator.deploy_case(case_data, output_path)
        
        # Validate deployment if requested
        if validate:
            click.echo("Validating deployment...")
            validator = CaseValidator()
            validation_result = validator.validate_deployment(output_path)
            
            if validation_result["valid"]:
                click.echo("✓ Deployment validation passed", color="green")
            else:
                click.echo("✗ Deployment validation failed:", color="red")
                for error in validation_result["errors"]:
                    click.echo(f"  - {error}", color="red")
                sys.exit(1)
        
        # Success message
        click.echo("")
        click.echo("✓ Case created successfully!", color="green")
        click.echo("")
        click.echo("Next steps:")
        click.echo(f"1. cd '{output_dir}'")
        click.echo("2. Place documents in docs/ subdirectories")
        click.echo("3. cd factuallm && make dev && make run")
        click.echo("4. Run ingestion: ./scripts/ingest.ps1 (Windows) or ./scripts/ingest.sh (Unix)")
        
    except Exception as e:
        click.echo(f"Error creating case: {e}", color="red")
        sys.exit(1)


@cli.command()
@click.argument("case_dir", type=click.Path(exists=True))
def validate(case_dir: str):
    """Validate an existing case deployment."""
    
    case_path = Path(case_dir)
    click.echo(f"Validating case at: {case_path}")
    
    try:
        validator = CaseValidator()
        result = validator.validate_deployment(case_path)
        
        if result["valid"]:
            click.echo("✓ Case validation passed", color="green")
            click.echo(f"Case: {result.get('case_name', 'Unknown')}")
            click.echo(f"Structure: {len(result.get('found_files', []))} required files found")
        else:
            click.echo("✗ Case validation failed:", color="red")
            for error in result["errors"]:
                click.echo(f"  - {error}", color="red")
            sys.exit(1)
            
    except Exception as e:
        click.echo(f"Error validating case: {e}", color="red")
        sys.exit(1)


@cli.command()
@click.argument("case_dir", type=click.Path(exists=True))
@click.option("--format", type=click.Choice(["json", "yaml"]), default="json", help="Output format")
def info(case_dir: str, format: str):
    """Display information about a case deployment."""
    
    case_path = Path(case_dir)
    
    try:
        # Load case configuration
        config_file = case_path / "case-config.json"
        if not config_file.exists():
            click.echo("No case configuration found", color="red")
            sys.exit(1)
        
        with open(config_file, 'r') as f:
            config = json.load(f)
        
        if format == "json":
            click.echo(json.dumps(config, indent=2))
        else:
            import yaml
            click.echo(yaml.dump(config, default_flow_style=False))
            
    except Exception as e:
        click.echo(f"Error reading case info: {e}", color="red")
        sys.exit(1)


@cli.command()
@click.argument("template_dir", type=click.Path())
@click.option("--output", type=click.Path(), help="Output file for generated template")
def init_template(template_dir: str, output: str):
    """Initialize a new template directory structure."""
    
    template_path = Path(template_dir)
    
    try:
        # Create template structure
        dirs = [
            "config",
            "documents", 
            "scripts"
        ]
        
        for dir_name in dirs:
            (template_path / dir_name).mkdir(parents=True, exist_ok=True)
        
        click.echo(f"✓ Template structure created at: {template_path}")
        
        # Create basic template files
        basic_templates = {
            "config/case-config.template.json": '{\n  "case": {\n    "name": "{CASE_NAME}"\n  }\n}',
            "documents/README.template.md": "# {CASE_NAME}\n\nCase Number: {CASE_NUMBER}\n",
            "scripts/example.template.sh": "#!/bin/bash\n# {CASE_NAME} script\n"
        }
        
        for file_path, content in basic_templates.items():
            full_path = template_path / file_path
            with open(full_path, 'w') as f:
                f.write(content)
        
        click.echo("✓ Basic template files created")
        
    except Exception as e:
        click.echo(f"Error initializing template: {e}", color="red")
        sys.exit(1)


if __name__ == "__main__":
    cli()