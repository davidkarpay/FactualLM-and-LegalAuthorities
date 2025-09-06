#!/usr/bin/env python3
"""
Comprehensive unified search interface for all Florida Legal Authorities.

Searches across:
- Florida Statutes (24,745 via existing FAISS index)
- Court Opinions (existing system)
- Jury Instructions (19 instructions)
- Criminal Procedure Rules (94 rules) - NEW
- Legal Relationships (414 mapped relationships)
"""

import json
import re
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple
from collections import defaultdict
from dataclasses import dataclass

@dataclass
class SearchResult:
    """Unified search result across all document types."""
    doc_id: str
    doc_type: str  # 'statute', 'jury_instruction', 'court_opinion', 'criminal_procedure_rule'
    title: str
    content: str
    score: float
    metadata: Dict[str, Any]
    snippet: str = ""


class ComprehensiveLegalSearchEngine:
    """Unified search engine for all Florida legal document types."""
    
    def __init__(self):
        self.jury_instructions: List[Dict] = []
        self.criminal_rules: List[Dict] = []
        self.relationships: List[Dict] = []
        
        # Regex patterns
        self.statute_refs_pattern = re.compile(r'\b(\d{1,4})\.(\d{2,4})(?:\((\d+)\))?(?:\(([a-z]+)\))?\b')
        self.rule_refs_pattern = re.compile(r'(?:Rule\s+)?(\d+\.\d+)', re.IGNORECASE)
        
    def load_all_sources(self, 
                        instructions_file: Path,
                        criminal_rules_file: Path,
                        relationships_file: Path):
        """Load all legal document sources."""
        self.load_jury_instructions(instructions_file)
        self.load_criminal_procedure_rules(criminal_rules_file)
        self.load_relationships(relationships_file)
        
    def load_jury_instructions(self, instructions_file: Path):
        """Load jury instructions for search."""
        if not instructions_file.exists():
            print(f"Warning: {instructions_file} not found")
            return
            
        with open(instructions_file, 'r') as f:
            self.jury_instructions = json.load(f)
        
        print(f"Loaded {len(self.jury_instructions)} jury instructions")
    
    def load_criminal_procedure_rules(self, rules_file: Path):
        """Load parsed criminal procedure rules."""
        if not rules_file.exists():
            print(f"Warning: {rules_file} not found")
            return
            
        with open(rules_file, 'r') as f:
            self.criminal_rules = json.load(f)
        
        print(f"Loaded {len(self.criminal_rules)} criminal procedure rules")
    
    def load_relationships(self, relationships_file: Path):
        """Load legal document relationships."""
        if not relationships_file.exists():
            print(f"Warning: {relationships_file} not found")
            return
            
        with open(relationships_file, 'r') as f:
            data = json.load(f)
            self.relationships = data.get('relationships', [])
        
        print(f"Loaded {len(self.relationships)} legal relationships")
    
    def search_jury_instructions(self, query: str, max_results: int = 10) -> List[SearchResult]:
        """Search jury instructions using text matching."""
        results = []
        query_lower = query.lower()
        
        for instruction in self.jury_instructions:
            score = 0.0
            
            # Score based on different fields
            title = instruction.get('title', '').lower()
            content = instruction.get('full_text', '').lower()
            
            # Title match (highest weight)
            if query_lower in title:
                score += 0.4
            
            # Content match
            content_matches = content.count(query_lower)
            if content_matches > 0:
                score += min(0.6, content_matches * 0.1)
            
            # Statute reference match
            query_statutes = self.statute_refs_pattern.findall(query)
            if query_statutes:
                instruction_statutes = instruction.get('statutes_referenced', [])
                for stat_match in query_statutes:
                    statute_ref = f"{stat_match[0]}.{stat_match[1]}"
                    if statute_ref in instruction_statutes:
                        score += 0.3
            
            if score > 0:
                snippet = self._create_snippet(content, query_lower, 150)
                
                result = SearchResult(
                    doc_id=f"jury_{instruction['instruction_id']}",
                    doc_type="jury_instruction",
                    title=f"Instruction {instruction['instruction_id']}: {instruction['title']}",
                    content=instruction['full_text'],
                    score=score,
                    metadata={
                        'instruction_id': instruction['instruction_id'],
                        'chapter': instruction.get('chapter'),
                        'chapter_title': instruction.get('chapter_title'),
                        'statutes_referenced': instruction.get('statutes_referenced', []),
                        'source_url': instruction.get('source_url')
                    },
                    snippet=snippet
                )
                results.append(result)
        
        results.sort(key=lambda x: x.score, reverse=True)
        return results[:max_results]
    
    def search_criminal_procedure_rules(self, query: str, max_results: int = 10) -> List[SearchResult]:
        """Search criminal procedure rules using text matching."""
        results = []
        query_lower = query.lower()
        
        for rule in self.criminal_rules:
            score = 0.0
            
            # Score based on different fields
            title = rule.get('rule_title', '').lower()
            content = rule.get('full_text', '').lower()
            rule_number = rule.get('rule_number', '')
            
            # Exact rule number match (highest weight)
            if query_lower == rule_number.lower():
                score += 1.0
            elif query_lower in rule_number.lower():
                score += 0.8
            
            # Title match
            if query_lower in title:
                score += 0.4
            
            # Content match
            content_matches = content.count(query_lower)
            if content_matches > 0:
                score += min(0.6, content_matches * 0.05)  # Lower weight due to longer content
            
            # Cross-reference match
            cross_refs = ' '.join(rule.get('cross_references', [])).lower()
            if query_lower in cross_refs:
                score += 0.3
            
            if score > 0:
                snippet = self._create_snippet(content, query_lower, 200)
                
                result = SearchResult(
                    doc_id=f"rule_{rule_number}",
                    doc_type="criminal_procedure_rule",
                    title=f"Rule {rule_number}: {rule.get('rule_title', 'Untitled')}",
                    content=rule.get('full_text', ''),
                    score=score,
                    metadata={
                        'rule_number': rule_number,
                        'section_title': rule.get('section_title'),
                        'effective_date': rule.get('effective_date'),
                        'cross_references': rule.get('cross_references', []),
                        'source_url': rule.get('source_url')
                    },
                    snippet=snippet
                )
                results.append(result)
        
        results.sort(key=lambda x: x.score, reverse=True)
        return results[:max_results]
    
    def search_by_rule_reference(self, rule_ref: str) -> Dict[str, List[SearchResult]]:
        """Find all documents that reference a specific Criminal Procedure Rule."""
        results = {
            'jury_instructions': [],
            'criminal_procedure_rules': [],
            'court_opinions': []
        }
        
        # Search jury instructions for rule references
        for instruction in self.jury_instructions:
            content = instruction.get('full_text', '')
            if re.search(rf'\b{re.escape(rule_ref)}\b', content, re.IGNORECASE):
                result = SearchResult(
                    doc_id=f"jury_{instruction['instruction_id']}",
                    doc_type="jury_instruction",
                    title=f"Instruction {instruction['instruction_id']}: {instruction['title']}",
                    content=instruction['full_text'],
                    score=1.0,
                    metadata={'instruction_id': instruction['instruction_id']}
                )
                results['jury_instructions'].append(result)
        
        # Search criminal procedure rules for cross-references
        for rule in self.criminal_rules:
            cross_refs = rule.get('cross_references', [])
            if any(rule_ref in ref for ref in cross_refs):
                result = SearchResult(
                    doc_id=f"rule_{rule['rule_number']}",
                    doc_type="criminal_procedure_rule",
                    title=f"Rule {rule['rule_number']}: {rule['rule_title']}",
                    content=rule['full_text'],
                    score=1.0,
                    metadata={'rule_number': rule['rule_number']}
                )
                results['criminal_procedure_rules'].append(result)
        
        return results
    
    def comprehensive_search(self, query: str, max_results_per_type: int = 5) -> Dict[str, Any]:
        """Perform comprehensive search across all document types."""
        results = {
            'jury_instructions': [],
            'criminal_procedure_rules': [],
            'statute_references': {},
            'rule_references': {},
            'related_documents': []
        }
        
        # 1. Search jury instructions
        jury_results = self.search_jury_instructions(query, max_results_per_type)
        results['jury_instructions'] = jury_results
        
        # 2. Search criminal procedure rules
        rule_results = self.search_criminal_procedure_rules(query, max_results_per_type)
        results['criminal_procedure_rules'] = rule_results
        
        # 3. Check for statute references in query
        statute_matches = self.statute_refs_pattern.findall(query)
        for stat_match in statute_matches:
            statute_ref = f"{stat_match[0]}.{stat_match[1]}"
            results['statute_references'][statute_ref] = self._find_docs_referencing_statute(statute_ref)
        
        # 4. Check for rule references in query
        rule_matches = self.rule_refs_pattern.findall(query)
        for rule_match in rule_matches:
            rule_ref = rule_match
            results['rule_references'][rule_ref] = self.search_by_rule_reference(rule_ref)
        
        # 5. Find related documents via relationships
        all_doc_ids = []
        all_doc_ids.extend([r.doc_id for r in jury_results[:2]])
        all_doc_ids.extend([r.doc_id for r in rule_results[:2]])
        
        for doc_id in all_doc_ids:
            related = self.get_related_documents(doc_id, 3)
            if related:
                results['related_documents'].append((doc_id, related))
        
        return results
    
    def _find_docs_referencing_statute(self, statute_ref: str) -> Dict[str, List[SearchResult]]:
        """Find all documents referencing a specific statute."""
        results = {
            'jury_instructions': [],
            'criminal_procedure_rules': []
        }
        
        # Search jury instructions
        for instruction in self.jury_instructions:
            statutes_referenced = instruction.get('statutes_referenced', [])
            if statute_ref in statutes_referenced:
                result = SearchResult(
                    doc_id=f"jury_{instruction['instruction_id']}",
                    doc_type="jury_instruction",
                    title=f"Instruction {instruction['instruction_id']}: {instruction['title']}",
                    content=instruction['full_text'],
                    score=1.0,
                    metadata={'statutes_referenced': statutes_referenced}
                )
                results['jury_instructions'].append(result)
        
        # Search criminal procedure rules
        for rule in self.criminal_rules:
            content = rule.get('full_text', '')
            if re.search(rf'\b{re.escape(statute_ref)}\b', content):
                result = SearchResult(
                    doc_id=f"rule_{rule['rule_number']}",
                    doc_type="criminal_procedure_rule",
                    title=f"Rule {rule['rule_number']}: {rule['rule_title']}",
                    content=rule['full_text'],
                    score=1.0,
                    metadata={'rule_number': rule['rule_number']}
                )
                results['criminal_procedure_rules'].append(result)
        
        return results
    
    def get_related_documents(self, doc_id: str, max_results: int = 5) -> List[Tuple[str, str, float]]:
        """Get documents related to the given document via relationships."""
        related = []
        
        for relationship in self.relationships:
            if relationship['source_id'] == doc_id:
                related.append((
                    relationship['target_id'],
                    relationship['relationship_type'],
                    relationship['confidence']
                ))
            elif relationship['target_id'] == doc_id:
                related.append((
                    relationship['source_id'],
                    f"reverse_{relationship['relationship_type']}",
                    relationship['confidence']
                ))
        
        related.sort(key=lambda x: x[2], reverse=True)
        return related[:max_results]
    
    def _create_snippet(self, content: str, query: str, max_length: int = 150) -> str:
        """Create a snippet around the query match."""
        content_lower = content.lower()
        query_lower = query.lower()
        
        match_pos = content_lower.find(query_lower)
        if match_pos == -1:
            return content[:max_length] + "..." if len(content) > max_length else content
        
        start = max(0, match_pos - max_length // 3)
        end = min(len(content), match_pos + len(query) + max_length // 3)
        
        snippet = content[start:end]
        
        if start > 0:
            snippet = "..." + snippet
        if end < len(content):
            snippet = snippet + "..."
            
        return snippet
    
    def format_comprehensive_results(self, results: Dict[str, Any]) -> str:
        """Format comprehensive search results for display."""
        output = []
        
        # Jury Instructions
        if results.get('jury_instructions'):
            output.append("=== JURY INSTRUCTIONS ===")
            for i, result in enumerate(results['jury_instructions'], 1):
                output.append(f"{i}. {result.title} (Score: {result.score:.2f})")
                if result.snippet:
                    output.append(f"   {result.snippet}")
                if result.metadata.get('statutes_referenced'):
                    statutes = ', '.join(result.metadata['statutes_referenced'][:3])
                    output.append(f"   References: §§ {statutes}")
                output.append("")
        
        # Criminal Procedure Rules
        if results.get('criminal_procedure_rules'):
            output.append("=== CRIMINAL PROCEDURE RULES ===")
            for i, result in enumerate(results['criminal_procedure_rules'], 1):
                output.append(f"{i}. {result.title} (Score: {result.score:.2f})")
                if result.snippet:
                    output.append(f"   {result.snippet}")
                if result.metadata.get('section_title'):
                    output.append(f"   Section: {result.metadata['section_title']}")
                if result.metadata.get('cross_references'):
                    refs = ', '.join(result.metadata['cross_references'][:3])
                    output.append(f"   Cross-refs: {refs}")
                output.append("")
        
        # Statute Cross-References
        if results.get('statute_references'):
            output.append("=== STATUTE CROSS-REFERENCES ===")
            for statute_ref, statute_results in results['statute_references'].items():
                output.append(f"Documents referencing § {statute_ref}:")
                
                for instr in statute_results.get('jury_instructions', []):
                    output.append(f"  - [Jury] {instr.title}")
                for rule in statute_results.get('criminal_procedure_rules', []):
                    output.append(f"  - [Rule] {rule.title}")
                output.append("")
        
        # Rule Cross-References
        if results.get('rule_references'):
            output.append("=== RULE CROSS-REFERENCES ===")
            for rule_ref, rule_results in results['rule_references'].items():
                output.append(f"Documents referencing Rule {rule_ref}:")
                
                for instr in rule_results.get('jury_instructions', []):
                    output.append(f"  - [Jury] {instr.title}")
                for rule in rule_results.get('criminal_procedure_rules', []):
                    output.append(f"  - [Rule] {rule.title}")
                output.append("")
        
        # Related Documents
        if results.get('related_documents'):
            output.append("=== RELATED DOCUMENTS ===")
            for doc_id, related_list in results['related_documents']:
                if related_list:
                    output.append(f"Related to {doc_id}:")
                    for related_id, rel_type, confidence in related_list[:2]:
                        output.append(f"  - {related_id} ({rel_type}, {confidence:.2f})")
                    output.append("")
        
        return "\n".join(output)


def main():
    """Main execution function for testing."""
    import argparse
    
    parser = argparse.ArgumentParser(description='Comprehensive Florida legal search')
    parser.add_argument('query', help='Search query')
    parser.add_argument('--instructions', type=Path,
                       default='data/jury_instructions/criminal_instructions.json',
                       help='Jury instructions file')
    parser.add_argument('--rules', type=Path,
                       default='data/criminal_procedure_rules/parsed_rules.json',
                       help='Criminal procedure rules file')
    parser.add_argument('--relationships', type=Path,
                       default='data/relationships/legal_relationships.json',
                       help='Legal relationships file')
    parser.add_argument('--max-results', type=int, default=5,
                       help='Maximum results per category')
    
    args = parser.parse_args()
    
    # Initialize comprehensive search engine
    search_engine = ComprehensiveLegalSearchEngine()
    search_engine.load_all_sources(args.instructions, args.rules, args.relationships)
    
    # Perform search
    print(f"Comprehensive Legal Search: '{args.query}'")
    print("=" * 80)
    
    results = search_engine.comprehensive_search(args.query, args.max_results)
    formatted_results = search_engine.format_comprehensive_results(results)
    
    print(formatted_results)
    
    if not any(results.values()):
        print("No results found.")


if __name__ == "__main__":
    main()