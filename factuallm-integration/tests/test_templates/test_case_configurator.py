"""Tests for case configurator."""

import pytest
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from src.generators.case_configurator import CaseConfigurator


@pytest.fixture
def sample_case_data():
    """Sample case data for testing."""
    return {
        "case_name": "State v. TestClient",
        "case_number": "TEST001",
        "client_name": "TESTCLIENT, JOHN",
        "jurisdiction": "Florida",
        "court_county": "Test County"
    }


@pytest.fixture
def configurator():
    """CaseConfigurator instance for testing."""
    return CaseConfigurator()


def test_generate_case_config(configurator, sample_case_data):
    """Test case configuration generation."""
    config = configurator.generate_case_config(sample_case_data)
    
    assert config["CASE_NAME"] == "State v. TestClient"
    assert config["CASE_NUMBER"] == "TEST001"
    assert config["CLIENT_NAME"] == "TESTCLIENT, JOHN"
    assert config["CLIENT_FIRST"] == "JOHN"
    assert config["CLIENT_LAST"] == "TESTCLIENT"
    assert config["JURISDICTION"] == "Florida"
    assert "SECRET_KEY" in config
    assert "DEPLOY_DATE" in config


def test_render_template(configurator):
    """Test template rendering."""
    # Create a temporary template directory
    with TemporaryDirectory() as temp_dir:
        template_dir = Path(temp_dir) / "templates"
        template_dir.mkdir()
        
        # Create a test template
        test_template = template_dir / "test.template"
        test_template.write_text("Case: {CASE_NAME}, Number: {CASE_NUMBER}")
        
        # Initialize configurator with temp template dir
        configurator = CaseConfigurator(template_dir)
        
        variables = {
            "CASE_NAME": "State v. Test",
            "CASE_NUMBER": "TEST123"
        }
        
        result = configurator.render_template("test.template", variables)
        assert result == "Case: State v. Test, Number: TEST123"


def test_create_case_directory(configurator, sample_case_data):
    """Test case directory creation."""
    with TemporaryDirectory() as temp_dir:
        output_dir = Path(temp_dir) / "test_case"
        config = configurator.generate_case_config(sample_case_data)
        
        configurator.create_case_directory(output_dir, config)
        
        # Check that required directories exist
        expected_dirs = [
            "docs/STATE_DISCOVERY",
            "docs/INVESTIGATION",
            "docs/DEFENSE_INTERNAL",
            "timeline",
            "scripts"
        ]
        
        for dir_path in expected_dirs:
            assert (output_dir / dir_path).exists()
            assert (output_dir / dir_path).is_dir()


def test_client_name_parsing(configurator):
    """Test client name parsing logic."""
    test_cases = [
        ("SMITH, JOHN", "JOHN", "SMITH"),
        ("DOE JANE", "JANE", "DOE"),
        ("SINGLENAME", "", "SINGLENAME"),
        ("", "", "")
    ]
    
    for client_name, expected_first, expected_last in test_cases:
        case_data = {"client_name": client_name}
        config = configurator.generate_case_config(case_data)
        
        assert config["CLIENT_FIRST"] == expected_first
        assert config["CLIENT_LAST"] == expected_last


def test_security_key_generation(configurator, sample_case_data):
    """Test that security keys are properly generated."""
    config1 = configurator.generate_case_config(sample_case_data)
    config2 = configurator.generate_case_config(sample_case_data)
    
    # Keys should be different between calls
    assert config1["SECRET_KEY"] != config2["SECRET_KEY"]
    assert config1["ADMIN_SECRET_KEY"] != config2["ADMIN_SECRET_KEY"]
    
    # Keys should be non-empty
    assert len(config1["SECRET_KEY"]) > 10
    assert len(config1["ADMIN_SECRET_KEY"]) > 10