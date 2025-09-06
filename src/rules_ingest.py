#!/usr/bin/env python3
"""
Ingest Florida Rules of Criminal Procedure from PDF.
"""

import re
import json
from pathlib import Path
from typing import Dict, List

import httpx
from pdfminer.high_level import extract_text

from opinion_sources import FSC_RULES_PDF

# Rule extraction pattern
RULE_PAT = re.compile(
    r'Rule\s+(\d+\.\d+[a-z]?)\.\s+([^\n]+)\n',
    re.MULTILINE
)

def download_rules_pdf() -> Path:
    """Download the Florida Criminal Procedure Rules PDF."""
    DATA_DIR = Path("data/opinions/raw")
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    
    pdf_path = DATA_DIR / "fl_crim_proc_rules.pdf"
    
    if pdf_path.exists():
        print(f"Rules PDF already exists at {pdf_path}")
        return pdf_path
    
    print(f"Downloading rules from {FSC_RULES_PDF}...")
    response = httpx.get(FSC_RULES_PDF, timeout=60)
    response.raise_for_status()
    
    pdf_path.write_bytes(response.content)
    print(f"Downloaded {len(response.content)} bytes to {pdf_path}")
    
    return pdf_path

def extract_rules(pdf_path: Path) -> List[Dict]:
    """Extract individual rules from PDF."""
    print(f"Extracting text from {pdf_path}...")
    text = extract_text(str(pdf_path))
    
    rules = []
    lines = text.split('\n')
    
    current_rule = None
    current_text = []
    
    for i, line in enumerate(lines):
        # Check if this line starts a new rule
        match = RULE_PAT.match(line)
        if match:
            # Save previous rule if exists
            if current_rule:
                rules.append({
                    'rule_number': current_rule['number'],
                    'rule_title': current_rule['title'],
                    'rule_text': '\n'.join(current_text).strip()
                })
            
            # Start new rule
            current_rule = {
                'number': match.group(1),
                'title': match.group(2).strip()
            }
            current_text = []
        elif current_rule:
            # Continue collecting text for current rule
            current_text.append(line)
    
    # Don't forget the last rule
    if current_rule:
        rules.append({
            'rule_number': current_rule['number'],
            'rule_title': current_rule['title'],
            'rule_text': '\n'.join(current_text).strip()
        })
    
    return rules

def parse_rule_structure(rule_text: str) -> Dict:
    """Parse rule text into structured subsections."""
    structure = {
        'subsections': [],
        'subdivisions': []
    }
    
    # Pattern for subsections like (a), (b), etc.
    subsection_pat = re.compile(r'^\s*\(([a-z])\)\s+(.+)', re.MULTILINE)
    
    # Pattern for subdivisions like (1), (2), etc.
    subdivision_pat = re.compile(r'^\s*\((\d+)\)\s+(.+)', re.MULTILINE)
    
    # Extract subsections
    for match in subsection_pat.finditer(rule_text):
        structure['subsections'].append({
            'marker': match.group(1),
            'text': match.group(2).strip()
        })
    
    # Extract subdivisions
    for match in subdivision_pat.finditer(rule_text):
        structure['subdivisions'].append({
            'marker': match.group(1),
            'text': match.group(2).strip()
        })
    
    return structure

def ingest_rules() -> List[Dict]:
    """Main function to ingest and structure rules."""
    # Download PDF if needed
    pdf_path = download_rules_pdf()
    
    # Extract rules
    rules = extract_rules(pdf_path)
    print(f"Extracted {len(rules)} rules")
    
    # Add structure parsing
    for rule in rules:
        rule['structure'] = parse_rule_structure(rule['rule_text'])
    
    # Focus on key criminal procedure rules
    key_rules = [
        '3.191',  # Speedy Trial
        '3.850',  # Motion to Vacate
        '3.800',  # Correction of Sentence
        '3.170',  # Pleas
        '3.190',  # Pretrial Motions
        '3.220',  # Discovery
        '3.600',  # Jury Trial
        '3.690',  # Jury Instructions
        '3.851',  # Collateral Relief After Death Sentence
        '9.140',  # Appeal Proceedings in Criminal Cases
    ]
    
    # Filter and enhance key rules
    enhanced_rules = []
    for rule in rules:
        # Check if this is a key rule (handle subrules too)
        rule_base = rule['rule_number'].split('.')[0] + '.' + rule['rule_number'].split('.')[1][:3]
        if any(rule['rule_number'].startswith(kr) for kr in key_rules):
            rule['is_key_rule'] = True
            rule['rule_base'] = rule_base
            enhanced_rules.append(rule)
    
    return enhanced_rules

def main():
    """Ingest rules and save to JSON."""
    rules = ingest_rules()
    
    # Save to JSON
    JSON_DIR = Path("data/opinions/json")
    JSON_DIR.mkdir(parents=True, exist_ok=True)
    
    output_path = JSON_DIR / "fl_crim_proc_rules.json"
    output_path.write_text(json.dumps(rules, indent=2))
    
    print(f"\nSaved {len(rules)} rules to {output_path}")
    
    # Print summary
    print("\nKey Rules Extracted:")
    for rule in rules[:10]:  # Show first 10
        print(f"  Rule {rule['rule_number']}: {rule['rule_title'][:60]}...")
        if rule['structure']['subsections']:
            print(f"    - {len(rule['structure']['subsections'])} subsections")
        if rule['structure']['subdivisions']:
            print(f"    - {len(rule['structure']['subdivisions'])} subdivisions")

if __name__ == "__main__":
    main()