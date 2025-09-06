#!/usr/bin/env python3
"""
Parse Florida appellate opinions to extract doctrinal fields.
"""

import re
import json
from pathlib import Path
from typing import Dict, List, Optional

from bs4 import BeautifulSoup
from pdfminer.high_level import extract_text

# Data paths
RAW_DIR = Path("data/opinions/raw")
OUT_DIR = Path("data/opinions/json")

# Regex patterns for legal content
RE_DATE = re.compile(r'(January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2},?\s+\d{4}')
RE_CIT = re.compile(r'(\d+\s+So\. ?3d|\d+\s+So\. ?2d|\d{4}\s+WL\s+\d+)')
RE_STAT = re.compile(r'§\s?\d{1,4}\.\d{2,4}[A-Za-z]?|\b\d{1,4}\.\d{2,4}[A-Za-z]?\b')
RE_RULE = re.compile(r'Fla\.\s*R\.\s*(Crim\.|App\.)\s*P\.\s*\d\.\d+')

# Enhanced doctrinal patterns with broader standard detection
HEAD_PAT = re.compile(r'^(STANDARD(?:S)? OF REVIEW(?: AND BURDEN)?|SCOPE AND STANDARD OF REVIEW|LEGAL STANDARD|DISCUSSION|ANALYSIS|CONCLUSION|DISPOSITION|BACKGROUND|PROCEDURAL HISTORY|[A-Z][A-Z ]{3,})')
HOLDING_PAT = re.compile(r'\b(we (reverse|affirm|quash|remand)|accordingly,\s*(we|the court)\s*(reverse|remand|affirm))\b', re.I)
STD_PAT = re.compile(r'\b(standard(?:s)? of review|our review is\s+(de novo|plenary)|the applicable standard is|we review.*?(de novo|abuse of discretion|competent(?:,\s*)? substantial evidence)|review.*de novo|under.*de novo|this.*question.*de novo)\b', re.I)

def norm_ws(s: str) -> str:
    """Normalize whitespace."""
    return " ".join(s.split()) if s else ""

def read_text(path: Path) -> str:
    """Read text from PDF or HTML file."""
    if path.suffix == '.pdf':
        try:
            return extract_text(str(path))
        except Exception as e:
            print(f"Error reading PDF {path}: {e}")
            return ""
    elif path.suffix == '.html':
        try:
            soup = BeautifulSoup(path.read_text(), 'html.parser')
            # Remove script and style elements
            for script in soup(["script", "style"]):
                script.decompose()
            return soup.get_text()
        except Exception as e:
            print(f"Error reading HTML {path}: {e}")
            return ""
    else:
        return path.read_text()

def segment_blocks(text: str) -> List[str]:
    """Segment text into meaningful blocks."""
    # Split on double newlines or heading patterns
    blocks = []
    current = []
    
    for line in text.split('\n'):
        line = line.strip()
        if not line:
            if current:
                blocks.append('\n'.join(current))
                current = []
        elif HEAD_PAT.match(line):
            if current:
                blocks.append('\n'.join(current))
            current = [line]
        else:
            current.append(line)
    
    if current:
        blocks.append('\n'.join(current))
    
    return blocks

def extract_fields(text: str) -> Dict:
    """Extract doctrinal fields from opinion text."""
    fields = {}
    
    # Basic metadata
    fields["opinion_date"] = RE_DATE.search(text).group(0) if RE_DATE.search(text) else None
    fields["reporter_cite"] = RE_CIT.search(text).group(0) if RE_CIT.search(text) else None
    fields["statutes_cited"] = sorted(set(m.group(0).lstrip("§ ").strip() for m in RE_STAT.finditer(text)))
    fields["rules_cited"] = sorted(set(m.group(0) for m in RE_RULE.finditer(text)))
    
    # Segment and classify blocks
    blocks = segment_blocks(text)
    rule = []
    standard = []
    holding = []
    application = []
    
    for b in blocks:
        hb = b.splitlines()[0] if b else ""
        
        if STD_PAT.search(b):
            standard.append(b)
        
        if HOLDING_PAT.search(b) or hb.startswith("CONCLUSION") or hb.startswith("DISPOSITION"):
            holding.append(b)
        
        # Catch generic "Background" / "Analysis" split
        if hb.startswith("ANALYSIS") or hb.startswith("DISCUSSION"):
            application.append(b)
        
        if hb.startswith("BACKGROUND") or hb.startswith("FACTS") or hb.startswith("PROCEDURAL HISTORY"):
            pass  # Skip procedural/factual blocks for now
    
    # If empty, use fallbacks
    if not holding and "Accordingly" in text:
        holding.append("..." + text.split("Accordingly", 1)[1][:800])
    
    # Second pass: standards sometimes appear outside headings
    if not standard:
        candidates = []
        for m in STD_PAT.finditer(text):
            start = max(0, m.start()-240)
            end = min(len(text), m.end()+240)
            candidates.append(text[start:end])
        if candidates:
            standard.append("\n\n".join(candidates))
    
    fields["rule_blocks"] = rule
    fields["standard_blocks"] = standard
    fields["holding_blocks"] = holding
    fields["analysis_blocks"] = application
    
    return fields

def main():
    """Parse all downloaded opinions."""
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = 0
    
    # Load provenance map (hash -> url/title)
    index_map = {}
    idx_path = RAW_DIR / "index.jsonl"
    if idx_path.exists():
        for line in idx_path.read_text().splitlines():
            try:
                rec = json.loads(line)
                index_map[rec["hash"]] = {
                    "source_url": rec.get("url", ""),
                    "source_title": rec.get("title", "")
                }
            except Exception:
                pass
    
    # Process raw files
    for p in RAW_DIR.glob("*"):
        if p.suffix not in ['.pdf', '.html']:
            continue
            
        key = p.stem
        jout = OUT_DIR / f"{key}.json"
        
        if jout.exists():
            continue
        
        try:
            txt = read_text(p)
            if not txt:
                continue
                
            meta = extract_fields(txt)
            
            # Add provenance
            prov = index_map.get(key, {})
            
            rec = {
                "doc_id": key,
                "source_path": str(p),
                "source_url": prov.get("source_url", ""),
                "source_title": prov.get("source_title", ""),
                "text": txt[:400000],  # Truncate very long texts
                **meta
            }
            
            jout.write_text(json.dumps(rec, ensure_ascii=False, indent=2))
            out += 1
            
        except Exception as e:
            print(f"Error parsing {p}: {e}")
            continue
    
    print(f"Parsed {out} opinions")
    
    # Generate summary statistics
    stats = {
        "total": out,
        "with_holdings": 0,
        "with_standards": 0,
        "with_rules": 0,
        "statutes_cited": set(),
        "rules_cited": set()
    }
    
    for jfile in OUT_DIR.glob("*.json"):
        try:
            doc = json.loads(jfile.read_text())
            if doc.get("holding_blocks"):
                stats["with_holdings"] += 1
            if doc.get("standard_blocks"):
                stats["with_standards"] += 1
            if doc.get("rule_blocks"):
                stats["with_rules"] += 1
            stats["statutes_cited"].update(doc.get("statutes_cited", []))
            stats["rules_cited"].update(doc.get("rules_cited", []))
        except Exception:
            pass
    
    # Convert sets to counts for JSON serialization
    stats["statutes_cited"] = len(stats["statutes_cited"])
    stats["rules_cited"] = len(stats["rules_cited"])
    
    print("\nParsing Statistics:")
    for key, value in stats.items():
        print(f"  {key}: {value}")
    
    # Save statistics
    stats_path = OUT_DIR / "parsing_stats.json"
    stats_path.write_text(json.dumps(stats, indent=2))

if __name__ == "__main__":
    main()