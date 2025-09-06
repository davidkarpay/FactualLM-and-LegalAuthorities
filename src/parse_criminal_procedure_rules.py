#!/usr/bin/env python3
"""
Parser for Florida Rules of Criminal Procedure.

Extracts individual rules from the consolidated document and prepares them
for embedding and FAISS indexing.
"""

import json
import re
from pathlib import Path
from typing import List, Dict, Any
from dataclasses import dataclass, asdict


@dataclass
class CriminalProcedureRule:
    """Represents a single Florida Rule of Criminal Procedure."""
    rule_number: str        # e.g., "3.010"
    rule_title: str         # e.g., "SCOPE"
    section_title: str      # e.g., "I. SCOPE, PURPOSE, AND CONSTRUCTION"
    full_text: str          # Complete rule text
    effective_date: str     # When rule became effective
    amendments: List[str]   # List of amendment dates/citations
    source_url: str         # URL to full document
    cross_references: List[str]  # References to other rules/statutes


class CriminalProcedureRulesParser:
    """Parses the consolidated Criminal Procedure Rules document."""
    
    def __init__(self, rules_file: Path):
        self.rules_file = rules_file
        self.rules: List[CriminalProcedureRule] = []
        
        # Regex patterns
        self.rule_pattern = re.compile(r'RULE (\d+\.\d+)\.\s+([A-Z][A-Z\s&,\-():]+?)(?=\s{2,}|\n|$)', re.MULTILINE)
        self.section_pattern = re.compile(r'^([IVX]+)\.\s+([A-Z][A-Z\s&,\-()]+)', re.MULTILINE)
        self.effective_pattern = re.compile(r'Effective (\d{1,2}-\d{1,2}-\d{2,4})', re.IGNORECASE)
        self.amendment_pattern = re.compile(r'Amended (\d{1,2}-\d{1,2}-\d{2,4})', re.IGNORECASE)
        
    def load_and_parse(self) -> List[CriminalProcedureRule]:
        """Load the consolidated rules file and parse into individual rules."""
        print(f"Loading Criminal Procedure Rules from {self.rules_file}")
        
        if not self.rules_file.exists():
            print(f"Error: {self.rules_file} not found")
            return []
        
        with open(self.rules_file, 'r') as f:
            data = json.load(f)
        
        full_text = data.get('text', '')
        if not full_text:
            print("Error: No text content found in rules file")
            return []
        
        print(f"Loaded document with {len(full_text)} characters")
        
        # Extract section titles for context
        sections = self._extract_sections(full_text)
        print(f"Found {len(sections)} major sections")
        
        # Extract individual rules
        rules = self._extract_rules(full_text, sections)
        print(f"Parsed {len(rules)} individual rules")
        
        self.rules = rules
        return rules
    
    def _extract_sections(self, text: str) -> Dict[str, str]:
        """Extract major section titles (I., II., III., etc.)."""
        sections = {}
        
        section_matches = self.section_pattern.findall(text)
        for roman_num, section_title in section_matches:
            sections[roman_num] = section_title.strip()
        
        return sections
    
    def _extract_rules(self, text: str, sections: Dict[str, str]) -> List[CriminalProcedureRule]:
        """Extract individual rules from the text."""
        rules = []
        
        # Find all rule headers
        rule_matches = list(self.rule_pattern.finditer(text))
        
        for i, match in enumerate(rule_matches):
            rule_number = match.group(1)
            rule_title = match.group(2).strip()
            
            # Determine rule text boundaries
            start_pos = match.start()
            
            # Find end of this rule (start of next rule or end of document)
            if i + 1 < len(rule_matches):
                end_pos = rule_matches[i + 1].start()
            else:
                end_pos = len(text)
            
            rule_text = text[start_pos:end_pos].strip()
            
            # Determine which section this rule belongs to
            section_title = self._find_section_for_rule(rule_number, sections, text, start_pos)
            
            # Extract effective dates and amendments
            effective_dates = self.effective_pattern.findall(rule_text)
            amendments = self.amendment_pattern.findall(rule_text)
            
            # Clean up rule text (remove excessive whitespace, etc.)
            clean_text = self._clean_rule_text(rule_text)
            
            # Extract cross-references
            cross_refs = self._extract_cross_references(clean_text)
            
            rule = CriminalProcedureRule(
                rule_number=rule_number,
                rule_title=rule_title,
                section_title=section_title,
                full_text=clean_text,
                effective_date=effective_dates[0] if effective_dates else "",
                amendments=amendments,
                source_url="https://www.flcourts.org/Resources-Services/Court-Improvement/Rule-Adoption/Criminal-Procedure-Rules",
                cross_references=cross_refs
            )
            
            rules.append(rule)
        
        return rules
    
    def _find_section_for_rule(self, rule_number: str, sections: Dict[str, str], 
                               full_text: str, rule_position: int) -> str:
        """Find which major section a rule belongs to."""
        # Look backwards from rule position to find the most recent section header
        text_before_rule = full_text[:rule_position]
        
        # Find all section headers before this rule
        section_positions = []
        for roman_num, section_title in sections.items():
            pattern = rf'{roman_num}\.\s+{re.escape(section_title)}'
            matches = list(re.finditer(pattern, text_before_rule, re.IGNORECASE))
            if matches:
                section_positions.append((matches[-1].end(), f"{roman_num}. {section_title}"))
        
        if section_positions:
            # Return the section that appears last before this rule
            section_positions.sort()
            return section_positions[-1][1]
        
        return "General Provisions"
    
    def _clean_rule_text(self, text: str) -> str:
        """Clean up rule text formatting."""
        # Remove excessive whitespace
        text = re.sub(r'\s+', ' ', text)
        
        # Remove page headers/footers
        text = re.sub(r'Florida Rules of Criminal Procedure.*?\d+\s*', '', text)
        
        # Clean up line breaks and formatting artifacts
        text = re.sub(r'\s*\f\s*', '\n\n', text)  # Form feed to double newline
        text = re.sub(r'\n\s*\n\s*\n+', '\n\n', text)  # Multiple newlines to double
        
        return text.strip()
    
    def _extract_cross_references(self, text: str) -> List[str]:
        """Extract references to other rules and statutes."""
        cross_refs = []
        
        # Find rule references (e.g., "rule 3.010", "Rule 3.220")
        rule_refs = re.findall(r'[Rr]ule\s+(\d+\.\d+)', text)
        cross_refs.extend([f"Rule {ref}" for ref in rule_refs])
        
        # Find Florida Statute references
        statute_refs = re.findall(r'(?:[Ss]ection\s+)?(\d{1,4}\.\d{2,4})', text)
        cross_refs.extend([f"§ {ref}" for ref in statute_refs])
        
        # Remove duplicates while preserving order
        seen = set()
        unique_refs = []
        for ref in cross_refs:
            if ref not in seen:
                seen.add(ref)
                unique_refs.append(ref)
        
        return unique_refs[:10]  # Limit to first 10 to avoid clutter
    
    def save_parsed_rules(self, output_file: Path):
        """Save parsed rules to JSON file."""
        if not self.rules:
            print("No rules to save")
            return
        
        output_file.parent.mkdir(parents=True, exist_ok=True)
        
        # Convert to JSON-serializable format
        rules_data = [asdict(rule) for rule in self.rules]
        
        with open(output_file, 'w') as f:
            json.dump(rules_data, f, indent=2, ensure_ascii=False)
        
        print(f"Saved {len(self.rules)} parsed rules to {output_file}")
    
    def generate_summary(self) -> Dict[str, Any]:
        """Generate summary statistics of parsed rules."""
        if not self.rules:
            return {}
        
        # Count by section
        section_counts = {}
        for rule in self.rules:
            section = rule.section_title
            section_counts[section] = section_counts.get(section, 0) + 1
        
        # Count by rule number prefix (e.g., 3.0XX, 3.1XX)
        prefix_counts = {}
        for rule in self.rules:
            prefix = rule.rule_number[:3]  # e.g., "3.0", "3.1"
            prefix_counts[prefix] = prefix_counts.get(prefix, 0) + 1
        
        # Average text length
        avg_length = sum(len(rule.full_text) for rule in self.rules) / len(self.rules)
        
        # Rules with most cross-references
        most_refs = sorted(self.rules, key=lambda r: len(r.cross_references), reverse=True)[:5]
        
        return {
            "total_rules": len(self.rules),
            "sections": section_counts,
            "rule_prefixes": prefix_counts,
            "average_text_length": int(avg_length),
            "rules_with_most_references": [
                {
                    "rule": f"{r.rule_number} - {r.rule_title}",
                    "cross_references": len(r.cross_references),
                    "refs": r.cross_references[:3]
                }
                for r in most_refs
            ]
        }


def main():
    """Main execution function."""
    import argparse
    
    parser = argparse.ArgumentParser(description='Parse Florida Criminal Procedure Rules')
    parser.add_argument('--input', type=Path,
                       default='data/opinions/json/fl_crim_proc_rules.json',
                       help='Input consolidated rules JSON file')
    parser.add_argument('--output', type=Path,
                       default='data/criminal_procedure_rules/parsed_rules.json',
                       help='Output parsed rules JSON file')
    parser.add_argument('--summary', action='store_true',
                       help='Show summary statistics')
    
    args = parser.parse_args()
    
    # Parse the rules
    parser_instance = CriminalProcedureRulesParser(args.input)
    rules = parser_instance.load_and_parse()
    
    if not rules:
        print("No rules were parsed")
        return
    
    # Save parsed rules
    parser_instance.save_parsed_rules(args.output)
    
    # Show summary if requested
    if args.summary:
        summary = parser_instance.generate_summary()
        
        print("\n=== FLORIDA CRIMINAL PROCEDURE RULES SUMMARY ===")
        print(f"Total Rules: {summary['total_rules']}")
        
        print("\nRules by Section:")
        for section, count in sorted(summary['sections'].items()):
            print(f"  {section}: {count}")
        
        print(f"\nAverage Rule Length: {summary['average_text_length']} characters")
        
        print("\nRules with Most Cross-References:")
        for rule_info in summary['rules_with_most_references']:
            print(f"  {rule_info['rule']} ({rule_info['cross_references']} refs)")
            if rule_info['refs']:
                print(f"    Examples: {', '.join(rule_info['refs'])}")


if __name__ == "__main__":
    main()