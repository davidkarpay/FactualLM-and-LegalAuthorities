"""Case deployment validator for FactualLM Case Template."""

import json
import subprocess
from pathlib import Path
from typing import Dict, List, Any, Optional
import requests


class CaseValidator:
    """Validates FactualLM case deployments."""
    
    def __init__(self):
        """Initialize validator."""
        self.required_files = [
            "README.md",
            "case-config.json",
            "factuallm/.env",
            "timeline/events.csv",
            "scripts/ingest.ps1",
            "scripts/ingest.sh"
        ]
        
        self.required_directories = [
            "docs/STATE_DISCOVERY",
            "docs/INVESTIGATION",
            "docs/DEFENSE_INTERNAL",
            "factuallm",
            "timeline",
            "scripts"
        ]
    
    def validate_deployment(self, case_dir: Path) -> Dict[str, Any]:
        """Validate complete case deployment."""
        case_dir = Path(case_dir)
        errors = []
        warnings = []
        found_files = []
        
        # Check if directory exists
        if not case_dir.exists():
            return {
                "valid": False,
                "errors": [f"Case directory does not exist: {case_dir}"],
                "warnings": [],
                "found_files": []
            }
        
        # Validate directory structure
        for req_dir in self.required_directories:
            dir_path = case_dir / req_dir
            if not dir_path.exists():
                errors.append(f"Missing required directory: {req_dir}")
            elif not dir_path.is_dir():
                errors.append(f"Path exists but is not a directory: {req_dir}")
        
        # Validate required files
        for req_file in self.required_files:
            file_path = case_dir / req_file
            if not file_path.exists():
                errors.append(f"Missing required file: {req_file}")
            else:
                found_files.append(req_file)
        
        # Validate case configuration
        config_errors = self._validate_case_config(case_dir)
        errors.extend(config_errors)
        
        # Validate FactualLM installation
        factuallm_errors = self._validate_factuallm_installation(case_dir)
        errors.extend(factuallm_errors)
        
        # Validate timeline structure
        timeline_errors = self._validate_timeline(case_dir)
        errors.extend(timeline_errors)
        
        # Check for common issues
        warning_checks = self._check_warnings(case_dir)
        warnings.extend(warning_checks)
        
        # Load case info for metadata
        case_info = {}
        config_file = case_dir / "case-config.json"
        if config_file.exists():
            try:
                with open(config_file, 'r') as f:
                    config = json.load(f)
                    case_info = {
                        "case_name": config.get("case", {}).get("name", "Unknown"),
                        "case_number": config.get("case", {}).get("number", "Unknown"),
                        "client_name": config.get("case", {}).get("client", {}).get("name", "Unknown")
                    }
            except json.JSONDecodeError:
                errors.append("Invalid JSON in case-config.json")
        
        return {
            "valid": len(errors) == 0,
            "errors": errors,
            "warnings": warnings,
            "found_files": found_files,
            **case_info
        }
    
    def _validate_case_config(self, case_dir: Path) -> List[str]:
        """Validate case configuration file."""
        errors = []
        config_file = case_dir / "case-config.json"
        
        if not config_file.exists():
            return ["Missing case-config.json file"]
        
        try:
            with open(config_file, 'r') as f:
                config = json.load(f)
            
            # Check required fields
            required_fields = [
                ("case", "name"),
                ("case", "number"),
                ("case", "client", "name"),
                ("deployment", "date")
            ]
            
            for field_path in required_fields:
                current = config
                try:
                    for field in field_path:
                        current = current[field]
                    if not current:
                        errors.append(f"Empty required field: {'.'.join(field_path)}")
                except KeyError:
                    errors.append(f"Missing required field: {'.'.join(field_path)}")
            
        except json.JSONDecodeError as e:
            errors.append(f"Invalid JSON in case-config.json: {e}")
        
        return errors
    
    def _validate_factuallm_installation(self, case_dir: Path) -> List[str]:
        """Validate FactualLM installation."""
        errors = []
        factuallm_dir = case_dir / "factuallm"
        
        if not factuallm_dir.exists():
            return ["FactualLM directory not found"]
        
        # Check for git repository
        if not (factuallm_dir / ".git").exists():
            errors.append("FactualLM directory is not a git repository")
        
        # Check for essential files
        essential_files = [
            "README.md",
            "Makefile", 
            "backend/pyproject.toml",
            "frontend/package.json"
        ]
        
        for file_path in essential_files:
            if not (factuallm_dir / file_path).exists():
                errors.append(f"Missing essential FactualLM file: {file_path}")
        
        # Validate .env file
        env_file = factuallm_dir / ".env"
        if env_file.exists():
            try:
                with open(env_file, 'r') as f:
                    env_content = f.read()
                    
                # Check for template variables that weren't substituted
                if "{" in env_content and "}" in env_content:
                    errors.append(".env file contains unsubstituted template variables")
                    
                # Check for required environment variables
                required_env_vars = ["DATABASE_URL", "SECRET_KEY", "CASE_NAME", "CASE_NUMBER"]
                for var in required_env_vars:
                    if f"{var}=" not in env_content:
                        errors.append(f"Missing environment variable in .env: {var}")
            except Exception as e:
                errors.append(f"Error reading .env file: {e}")
        
        return errors
    
    def _validate_timeline(self, case_dir: Path) -> List[str]:
        """Validate timeline structure and data."""
        errors = []
        timeline_dir = case_dir / "timeline"
        
        if not timeline_dir.exists():
            return ["Timeline directory not found"]
        
        # Check events.csv
        events_file = timeline_dir / "events.csv"
        if not events_file.exists():
            errors.append("Timeline events.csv file not found")
        else:
            try:
                with open(events_file, 'r') as f:
                    content = f.read()
                    
                # Check for CSV header
                if not content.startswith("id,datetime_start"):
                    errors.append("Timeline events.csv missing proper CSV header")
                
                # Check for template variables
                if "{" in content and "}" in content:
                    errors.append("Timeline events.csv contains unsubstituted template variables")
                    
            except Exception as e:
                errors.append(f"Error reading timeline events.csv: {e}")
        
        return errors
    
    def _check_warnings(self, case_dir: Path) -> List[str]:
        """Check for common issues that don't prevent deployment."""
        warnings = []
        
        # Check if document directories are empty
        doc_dirs = ["docs/STATE_DISCOVERY", "docs/INVESTIGATION", "docs/DEFENSE_INTERNAL"]
        for doc_dir in doc_dirs:
            dir_path = case_dir / doc_dir
            if dir_path.exists() and dir_path.is_dir():
                if not any(dir_path.iterdir()):
                    warnings.append(f"Document directory is empty: {doc_dir}")
        
        # Check script permissions on Unix systems
        script_files = ["scripts/ingest.sh"]
        for script_file in script_files:
            script_path = case_dir / script_file
            if script_path.exists():
                import stat
                mode = script_path.stat().st_mode
                if not (mode & stat.S_IXUSR):
                    warnings.append(f"Script file may not be executable: {script_file}")
        
        return warnings
    
    def validate_api_connectivity(self, api_url: str = "http://127.0.0.1:8000", timeout: int = 10) -> Dict[str, Any]:
        """Validate FactualLM API connectivity."""
        try:
            response = requests.get(f"{api_url}/api/v1/health", timeout=timeout)
            response.raise_for_status()
            
            return {
                "connected": True,
                "status_code": response.status_code,
                "response": response.json() if response.headers.get("content-type", "").startswith("application/json") else response.text
            }
        except requests.exceptions.RequestException as e:
            return {
                "connected": False,
                "error": str(e)
            }
    
    def validate_dependencies(self, case_dir: Path) -> Dict[str, Any]:
        """Validate system dependencies for FactualLM."""
        results = {
            "python": self._check_python(),
            "nodejs": self._check_nodejs(),
            "git": self._check_git(),
            "curl": self._check_curl(),
            "make": self._check_make()
        }
        
        results["all_satisfied"] = all(dep["available"] for dep in results.values())
        
        return results
    
    def _check_python(self) -> Dict[str, Any]:
        """Check Python availability and version."""
        try:
            result = subprocess.run(["python", "--version"], capture_output=True, text=True, timeout=5)
            if result.returncode == 0:
                version = result.stdout.strip()
                return {"available": True, "version": version}
            else:
                return {"available": False, "error": "Python not found"}
        except Exception as e:
            return {"available": False, "error": str(e)}
    
    def _check_nodejs(self) -> Dict[str, Any]:
        """Check Node.js availability and version."""
        try:
            result = subprocess.run(["node", "--version"], capture_output=True, text=True, timeout=5)
            if result.returncode == 0:
                version = result.stdout.strip()
                return {"available": True, "version": version}
            else:
                return {"available": False, "error": "Node.js not found"}
        except Exception as e:
            return {"available": False, "error": str(e)}
    
    def _check_git(self) -> Dict[str, Any]:
        """Check Git availability and version."""
        try:
            result = subprocess.run(["git", "--version"], capture_output=True, text=True, timeout=5)
            if result.returncode == 0:
                version = result.stdout.strip()
                return {"available": True, "version": version}
            else:
                return {"available": False, "error": "Git not found"}
        except Exception as e:
            return {"available": False, "error": str(e)}
    
    def _check_curl(self) -> Dict[str, Any]:
        """Check curl availability and version."""
        try:
            result = subprocess.run(["curl", "--version"], capture_output=True, text=True, timeout=5)
            if result.returncode == 0:
                version_line = result.stdout.split('\n')[0]
                return {"available": True, "version": version_line}
            else:
                return {"available": False, "error": "curl not found"}
        except Exception as e:
            return {"available": False, "error": str(e)}
    
    def _check_make(self) -> Dict[str, Any]:
        """Check make availability and version."""
        try:
            result = subprocess.run(["make", "--version"], capture_output=True, text=True, timeout=5)
            if result.returncode == 0:
                version_line = result.stdout.split('\n')[0]
                return {"available": True, "version": version_line}
            else:
                return {"available": False, "error": "make not found"}
        except Exception as e:
            return {"available": False, "error": str(e)}