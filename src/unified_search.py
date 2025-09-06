#!/usr/bin/env python3
"""
Unified search interface for Florida Legal Authorities.

Searches across:
- Florida Statutes (via existing FAISS index)
- Jury Instructions (via text search)
- Court Opinions (via existing system)
- Legal Relationships (via relationship mapper)
"""

import json
import re
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple
from collections import defaultdict
from dataclasses import dataclass

@dataclass
class SearchResult:
    """Unified search result."""
    doc_id: str
    doc_type: str  # 'statute', 'jury_instruction', 'court_opinion'
    title: str
    content: str
    score: float
    metadata: Dict[str, Any]
    snippet: str = ""

class UnifiedSearchEngine:
    """Unified search engine for all legal document types."""
    
    def __init__(self):
        self.jury_instructions: List[Dict] = []
        self.relationships: List[Dict] = []
        self.statute_refs_pattern = re.compile(r'\b(\d{1,4})\.(\d{2,4})(?:\((\d+)\))?(?:\(([a-z]+)\))?\b')
        
    def load_jury_instructions(self, instructions_file: Path):
        """Load jury instructions for text-based search."""
        print(f"Loading jury instructions from {instructions_file}")
        
        if not instructions_file.exists():
            print(f"Warning: {instructions_file} not found")
            return
            
        with open(instructions_file, 'r') as f:
            self.jury_instructions = json.load(f)
        
        print(f"Loaded {len(self.jury_instructions)} jury instructions")
    
    def load_relationships(self, relationships_file: Path):
        """Load legal document relationships."""
        print(f"Loading relationships from {relationships_file}")
        
        if not relationships_file.exists():
            print(f"Warning: {relationships_file} not found")
            return
            
        with open(relationships_file, 'r') as f:
            data = json.load(f)
            self.relationships = data.get('relationships', [])
        
        print(f"Loaded {len(self.relationships)} relationships")
    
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
            
            # Elements match
            elements = ' '.join(instruction.get('elements', [])).lower()
            if query_lower in elements:
                score += 0.2
                
            if score > 0:
                # Create snippet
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
        
        # Sort by score and limit
        results.sort(key=lambda x: x.score, reverse=True)
        return results[:max_results]
    
    def _create_snippet(self, content: str, query: str, max_length: int = 150) -> str:
        """Create a snippet around the query match."""
        content_lower = content.lower()
        query_lower = query.lower()
        
        match_pos = content_lower.find(query_lower)
        if match_pos == -1:
            return content[:max_length] + "..." if len(content) > max_length else content
        
        # Find snippet boundaries
        start = max(0, match_pos - max_length // 3)
        end = min(len(content), match_pos + len(query) + max_length // 3)
        
        snippet = content[start:end]
        
        # Add ellipsis if needed
        if start > 0:
            snippet = "..." + snippet
        if end < len(content):
            snippet = snippet + "..."
            
        return snippet
    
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
                # Reverse relationship
                related.append((
                    relationship['source_id'],
                    f"reverse_{relationship['relationship_type']}",
                    relationship['confidence']
                ))
        
        # Sort by confidence and limit
        related.sort(key=lambda x: x[2], reverse=True)
        return related[:max_results]
    
    def search_by_statute_reference(self, statute_ref: str) -> Dict[str, List[SearchResult]]:
        """Find all documents that reference a specific statute."""
        results = {
            'jury_instructions': [],
            'court_opinions': [],
            'related_statutes': []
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
                    score=1.0,  # Perfect match for statute reference
                    metadata={
                        'instruction_id': instruction['instruction_id'],
                        'chapter': instruction.get('chapter'),
                        'statutes_referenced': statutes_referenced,
                        'source_url': instruction.get('source_url')
                    }
                )
                results['jury_instructions'].append(result)
        
        return results
    
    def comprehensive_search(self, query: str, max_results_per_type: int = 5) -> Dict[str, List[SearchResult]]:
        """Perform comprehensive search across all document types."""
        results = {
            'jury_instructions': [],
            'statute_references': {},
            'related_documents': []
        }
        
        # 1. Search jury instructions
        jury_results = self.search_jury_instructions(query, max_results_per_type)
        results['jury_instructions'] = jury_results
        
        # 2. Check if query contains statute references
        statute_matches = self.statute_refs_pattern.findall(query)
        for stat_match in statute_matches:
            statute_ref = f"{stat_match[0]}.{stat_match[1]}"
            statute_results = self.search_by_statute_reference(statute_ref)
            results['statute_references'][statute_ref] = statute_results
        
        # 3. Find related documents for top results
        all_doc_ids = [r.doc_id for r in jury_results[:3]]  # Top 3 results
        
        for doc_id in all_doc_ids:
            related = self.get_related_documents(doc_id, 3)
            if related:
                results['related_documents'].extend([(doc_id, related)])
        
        return results
    
    def format_search_results(self, results: Dict[str, Any]) -> str:
        """Format search results for display."""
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
        
        # Statute References  
        if results.get('statute_references'):
            output.append("=== STATUTE CROSS-REFERENCES ===")
            for statute_ref, statute_results in results['statute_references'].items():
                output.append(f"Documents referencing § {statute_ref}:")
                
                for instr in statute_results.get('jury_instructions', []):
                    output.append(f"  - {instr.title}")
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
    
    parser = argparse.ArgumentParser(description='Unified legal search')
    parser.add_argument('query', help='Search query')
    parser.add_argument('--instructions', type=Path,
                       default='data/jury_instructions/criminal_instructions.json',
                       help='Jury instructions file')
    parser.add_argument('--relationships', type=Path,
                       default='data/relationships/legal_relationships.json',
                       help='Legal relationships file')
    parser.add_argument('--max-results', type=int, default=5,
                       help='Maximum results per category')
    
    args = parser.parse_args()
    
    # Initialize search engine
    search_engine = UnifiedSearchEngine()
    search_engine.load_jury_instructions(args.instructions)
    search_engine.load_relationships(args.relationships)
    
    # Perform search
    print(f"Searching for: '{args.query}'")
    print("=" * 60)
    
    results = search_engine.comprehensive_search(args.query, args.max_results)
    formatted_results = search_engine.format_search_results(results)
    
    print(formatted_results)
    
    if not any(results.values()):
        print("No results found.")


if __name__ == "__main__":
    main()