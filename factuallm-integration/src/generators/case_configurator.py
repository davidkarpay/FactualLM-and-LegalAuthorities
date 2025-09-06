"""Case configuration generator for FactualLM Case Template."""

import json
import os
import secrets
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Optional
from jinja2 import Template, Environment, FileSystemLoader
import git
import shutil


class CaseConfigurator:
    """Generates case-specific configurations from templates."""
    
    def __init__(self, template_dir: Optional[Path] = None):
        """Initialize configurator with template directory."""
        if template_dir is None:
            template_dir = Path(__file__).parent.parent.parent / "templates"
        
        self.template_dir = Path(template_dir)
        self.jinja_env = Environment(
            loader=FileSystemLoader(str(self.template_dir)),
            trim_blocks=True,
            lstrip_blocks=True
        )
    
    def generate_case_config(self, case_data: Dict[str, Any]) -> Dict[str, Any]:
        """Generate complete case configuration with defaults."""
        now = datetime.now()
        
        # Extract client name parts
        client_name = case_data.get("client_name", "")
        name_parts = client_name.split(", ") if ", " in client_name else client_name.split()
        client_last = name_parts[0] if name_parts else ""
        client_first = name_parts[1] if len(name_parts) > 1 else ""
        
        config = {
            # Case information
            "CASE_NAME": case_data.get("case_name", f"State v. {client_last}"),
            "CASE_NUMBER": case_data.get("case_number", ""),
            "CLIENT_NAME": client_name,
            "CLIENT_FIRST": client_first,
            "CLIENT_LAST": client_last,
            
            # Court information
            "JURISDICTION": case_data.get("jurisdiction", "Florida"),
            "COURT_SYSTEM": case_data.get("court_system", "Circuit Court"),
            "COURT_COUNTY": case_data.get("court_county", ""),
            "COURT_ADDRESS": case_data.get("court_address", ""),
            
            # Deployment metadata
            "DEPLOY_DATE": now.strftime("%Y-%m-%d"),
            "DEPLOY_TIMESTAMP": int(now.timestamp()),
            "DEPLOY_USER": case_data.get("deploy_user", os.getenv("USER", "unknown")),
            "TEMPLATE_VERSION": "1.0.0",
            
            # Security
            "SECRET_KEY": secrets.token_urlsafe(32),
            "ADMIN_SECRET_KEY": secrets.token_urlsafe(32),
        }
        
        return config
    
    def render_template(self, template_path: str, variables: Dict[str, Any]) -> str:
        """Render a template file with the given variables."""
        template = self.jinja_env.get_template(template_path)
        return template.render(**variables)
    
    def create_case_directory(self, output_dir: Path, case_config: Dict[str, Any]) -> None:
        """Create complete case directory structure."""
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        
        # Create main directories
        dirs_to_create = [
            "docs/STATE_DISCOVERY",
            "docs/INVESTIGATION", 
            "docs/DEFENSE_INTERNAL",
            "timeline",
            "scripts"
        ]
        
        for dir_path in dirs_to_create:
            (output_dir / dir_path).mkdir(parents=True, exist_ok=True)
    
    def clone_factuallm_repo(self, output_dir: Path, repo_url: str = "https://github.com/davidkarpay/FactualLM.git") -> None:
        """Clone the FactualLM repository into the case directory."""
        factuallm_dir = output_dir / "factuallm"
        
        if factuallm_dir.exists():
            if (factuallm_dir / ".git").exists():
                print(f"FactualLM repo already exists at {factuallm_dir}")
                return
            else:
                # Directory exists but is not a git repo, backup and clone fresh
                backup_dir = factuallm_dir.parent / f"factuallm.bak-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
                shutil.move(str(factuallm_dir), str(backup_dir))
        
        print(f"Cloning FactualLM repository to {factuallm_dir}")
        git.Repo.clone_from(repo_url, str(factuallm_dir))
    
    def generate_config_files(self, output_dir: Path, case_config: Dict[str, Any]) -> None:
        """Generate all configuration files from templates."""
        output_dir = Path(output_dir)
        
        # Generate case config JSON
        config_content = self.render_template("config/case-config.template.json", case_config)
        with open(output_dir / "case-config.json", "w") as f:
            f.write(config_content)
        
        # Generate .env file for FactualLM
        env_content = self.render_template("config/.env.template", case_config)
        with open(output_dir / "factuallm" / ".env", "w") as f:
            f.write(env_content)
        
        # Generate case README
        readme_content = self.render_template("documents/README.template.md", case_config)
        with open(output_dir / "README.md", "w") as f:
            f.write(readme_content)
        
        # Generate timeline events CSV
        timeline_content = self.render_template("documents/timeline-events.template.csv", case_config)
        with open(output_dir / "timeline" / "events.csv", "w") as f:
            f.write(timeline_content)
    
    def deploy_case(self, case_data: Dict[str, Any], output_dir: Path) -> Dict[str, Any]:
        """Complete case deployment workflow."""
        print(f"Deploying case: {case_data.get('case_name', 'Unknown')}")
        
        # Generate configuration
        case_config = self.generate_case_config(case_data)
        
        # Create directory structure
        self.create_case_directory(output_dir, case_config)
        
        # Clone FactualLM repository
        self.clone_factuallm_repo(output_dir)
        
        # Generate configuration files
        self.generate_config_files(output_dir, case_config)
        
        print(f"Case deployed successfully to: {output_dir}")
        
        return case_config


if __name__ == "__main__":
    # Example usage
    configurator = CaseConfigurator()
    
    sample_case = {
        "case_name": "State v. Smith",
        "case_number": "24CF001234",
        "client_name": "SMITH, JOHN",
        "jurisdiction": "Florida",
        "court_county": "Palm Beach"
    }
    
    output_path = Path("./test_case_deployment")
    result = configurator.deploy_case(sample_case, output_path)
    print("Deployment configuration:", json.dumps(result, indent=2))