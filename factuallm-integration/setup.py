"""Setup script for FactualLM Case Template."""

from setuptools import setup, find_packages
from pathlib import Path

# Read the contents of README file
this_directory = Path(__file__).parent
long_description = (this_directory / "README.md").read_text(encoding='utf-8')

# Read requirements
requirements = (this_directory / "requirements.txt").read_text(encoding='utf-8').strip().split('\n')

setup(
    name="factuallm-case-template",
    version="1.0.0",
    author="FactualLM Team",
    author_email="support@factuallm.com",
    description="Template-driven case deployment system for FactualLM",
    long_description=long_description,
    long_description_content_type="text/markdown",
    url="https://github.com/davidkarpay/FactualLM-CaseTemplate",
    packages=find_packages(where="src"),
    package_dir={"": "src"},
    include_package_data=True,
    package_data={
        "factuallm_case_template": [
            "templates/**/*",
            "docs/**/*",
            "examples/**/*"
        ]
    },
    classifiers=[
        "Development Status :: 4 - Beta",
        "Intended Audience :: Legal Industry",
        "License :: OSI Approved :: MIT License",
        "Operating System :: OS Independent",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.9",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Topic :: Office/Business :: Legal",
        "Topic :: Software Development :: Libraries :: Python Modules",
    ],
    python_requires=">=3.9",
    install_requires=[
        req for req in requirements 
        if not req.startswith('#') and not req.startswith('pytest') and req.strip()
    ][:7],  # Install core dependencies only
    extras_require={
        "dev": [
            "pytest>=7.0.0",
            "pytest-cov>=4.0.0",
            "black>=22.0.0",
            "isort>=5.10.0",
            "flake8>=5.0.0",
            "mypy>=1.0.0",
        ],
        "docs": [
            "mkdocs>=1.4.0",
            "mkdocs-material>=8.5.0",
        ]
    },
    entry_points={
        "console_scripts": [
            "factuallm-template=cli:cli",
        ],
    },
    project_urls={
        "Bug Reports": "https://github.com/davidkarpay/FactualLM-CaseTemplate/issues",
        "Source": "https://github.com/davidkarpay/FactualLM-CaseTemplate",
        "Documentation": "https://github.com/davidkarpay/FactualLM-CaseTemplate/docs",
    },
)