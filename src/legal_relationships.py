#!/usr/bin/env python3
"""
Legal Cross-Reference Relationship Mapper

Builds relationships between:
- Florida Statutes (existing system)
- Court Opinions (existing system) 
- Jury Instructions (new)

Creates a unified knowledge graph for comprehensive legal research.
"""

import re
import json
from pathlib import Path
from typing import List, Dict, Set, Optional, Tuple
from dataclasses import dataclass, asdict
from collections import defaultdict
from datetime import datetime


@dataclass
class LegalRelationship:
    """Represents a relationship between two legal documents."""
    source_id: str          # e.g., "jury_11.1", "statute_782.04", "opinion_12345"
    source_type: str        # "jury_instruction", "statute", "court_opinion"
    target_id: str          # Referenced document ID
    target_type: str        # Type of referenced document
    relationship_type: str  # "cites_statute", "implements_statute", "precedent_for"
    confidence: float       # 0.0-1.0 confidence score
    context: str            # Text context where relationship was found
    metadata: Dict          # Additional metadata


@dataclass
class LegalDocument:
    """Unified representation of any legal document."""
    doc_id: str
    doc_type: str           # "jury_instruction", "statute", "court_opinion"
    title: str
    content: str
    citations: List[str]    # Legal citations mentioned
    statutes_cited: List[str]
    chapter: Optional[int]  # For instructions and statutes
    source_url: str
    metadata: Dict


class LegalRelationshipMapper:
    """Maps relationships between different types of legal documents."""
    
    def __init__(self):
        self.statute_pattern = re.compile(r'\b(\d{1,4})\.(\d{2,4})(?:\((\d+)\))?(?:\(([a-z]+)\))?\b')
        self.case_citation_pattern = re.compile(
            r'\b(\d+)\s+(So\.|So\s+2d|So\s+3d|Fla\.|F\.)\s*\d+\b', 
            re.IGNORECASE
        )
        self.relationships: List[LegalRelationship] = []
        self.documents: Dict[str, LegalDocument] = {}
    
    def load_statutes(self, statutes_file: Path) -> Dict[str, LegalDocument]:
        """Load Florida Statutes from the existing system."""
        print(f"Loading statutes from {statutes_file}")
        
        statutes = {}
        if not statutes_file.exists():
            print(f"Warning: {statutes_file} not found")
            return statutes
        
        # Handle both JSON and JSONL formats
        if statutes_file.suffix == '.jsonl':
            data = []
            with open(statutes_file, 'r') as f:
                for line in f:
                    if line.strip():
                        data.append(json.loads(line))
        else:
            with open(statutes_file, 'r') as f:
                data = json.load(f)
        
        for statute in data:
            section_code = statute.get('section_code') or statute.get('section', 'unknown')
            doc_id = f"statute_{section_code}"
            citations_found = self.statute_pattern.findall(statute.get('text', ''))
            
            legal_doc = LegalDocument(
                doc_id=doc_id,
                doc_type="statute",
                title=f"§ {section_code} - {statute.get('section_name', statute.get('name', 'Untitled'))}",
                content=statute.get('text', ''),
                citations=[f"Fla. Stat. § {section_code}"],
                statutes_cited=[f"{c[0]}.{c[1]}" for c in citations_found],
                chapter=statute.get('chapter_num') or statute.get('chapter'),
                source_url=statute.get('source_url', ''),
                metadata={
                    'section': section_code,
                    'chapter_name': statute.get('chapter_name', ''),
                    'citation': statute.get('citation', '')
                }
            )
            
            statutes[doc_id] = legal_doc
            self.documents[doc_id] = legal_doc
        
        print(f"Loaded {len(statutes)} statutes")
        return statutes
    
    def load_jury_instructions(self, instructions_file: Path) -> Dict[str, LegalDocument]:
        """Load jury instructions from the crawler output."""
        print(f"Loading jury instructions from {instructions_file}")
        
        instructions = {}
        if not instructions_file.exists():
            print(f"Warning: {instructions_file} not found")
            return instructions
        
        with open(instructions_file, 'r') as f:
            data = json.load(f)
        
        for instruction in data:
            doc_id = f"jury_{instruction['instruction_id']}"
            
            legal_doc = LegalDocument(
                doc_id=doc_id,
                doc_type="jury_instruction",
                title=f"Instruction {instruction['instruction_id']}: {instruction['title']}",
                content=instruction['full_text'],
                citations=[],  # Jury instructions don't have standard citations
                statutes_cited=instruction.get('statutes_referenced', []),
                chapter=instruction.get('chapter'),
                source_url=instruction['source_url'],
                metadata={
                    'instruction_id': instruction['instruction_id'],
                    'chapter_title': instruction.get('chapter_title', ''),
                    'elements': instruction.get('elements', []),
                    'jury_text': instruction.get('jury_text', []),
                    'judge_directions': instruction.get('judge_directions', []),
                    'variables': instruction.get('variables', [])
                }
            )
            
            instructions[doc_id] = legal_doc
            self.documents[doc_id] = legal_doc
        
        print(f"Loaded {len(instructions)} jury instructions")
        return instructions
    
    def load_court_opinions(self, opinions_dir: Path) -> Dict[str, LegalDocument]:
        """Load court opinions from existing system."""
        print(f"Loading court opinions from {opinions_dir}")
        
        opinions = {}
        
        # Look for opinion files in various formats
        opinion_files = list(opinions_dir.glob("*.json")) + list(opinions_dir.glob("*.jsonl"))
        
        for file_path in opinion_files:
            try:
                if file_path.suffix == '.jsonl':
                    # JSONL format - one JSON per line
                    with open(file_path, 'r') as f:
                        for line_num, line in enumerate(f):
                            if line.strip():
                                opinion = json.loads(line)
                                doc_id = f"opinion_{opinion.get('id', f'{file_path.stem}_{line_num}')}"
                                opinions[doc_id] = self._create_opinion_document(opinion, doc_id)
                else:
                    # Regular JSON format
                    with open(file_path, 'r') as f:
                        data = json.load(f)
                    
                    if isinstance(data, list):
                        for i, opinion in enumerate(data):
                            doc_id = f"opinion_{opinion.get('id', f'{file_path.stem}_{i}')}"
                            opinions[doc_id] = self._create_opinion_document(opinion, doc_id)
                    else:
                        doc_id = f"opinion_{data.get('id', file_path.stem)}"
                        opinions[doc_id] = self._create_opinion_document(data, doc_id)
                        
            except Exception as e:
                print(f"Error loading {file_path}: {e}")
                continue
        
        # Add to main document collection
        for doc_id, doc in opinions.items():
            self.documents[doc_id] = doc
        
        print(f"Loaded {len(opinions)} court opinions")
        return opinions
    
    def _create_opinion_document(self, opinion_data: Dict, doc_id: str) -> LegalDocument:
        """Create a LegalDocument from court opinion data."""
        content = opinion_data.get('content', '') or opinion_data.get('text', '')
        title = opinion_data.get('title', '') or opinion_data.get('case_name', 'Untitled Opinion')
        
        # Extract statute citations from content
        statute_citations = self.statute_pattern.findall(content)
        statutes_cited = [f"{c[0]}.{c[1]}" for c in statute_citations]
        
        return LegalDocument(
            doc_id=doc_id,
            doc_type="court_opinion",
            title=title,
            content=content,
            citations=opinion_data.get('citations', []),
            statutes_cited=statutes_cited,
            chapter=None,
            source_url=opinion_data.get('source_url', ''),
            metadata={
                'court': opinion_data.get('court', ''),
                'date': opinion_data.get('date', ''),
                'judges': opinion_data.get('judges', []),
                'case_number': opinion_data.get('case_number', ''),
                'disposition': opinion_data.get('disposition', '')
            }
        )
    
    def build_relationships(self) -> List[LegalRelationship]:
        """Build all cross-references between legal documents."""
        print("Building legal document relationships...")
        
        self.relationships.clear()
        
        # Build relationships for each document type
        for doc_id, doc in self.documents.items():
            if doc.doc_type == "jury_instruction":
                self._build_jury_instruction_relationships(doc)
            elif doc.doc_type == "court_opinion":
                self._build_court_opinion_relationships(doc)
            elif doc.doc_type == "statute":
                self._build_statute_relationships(doc)
        
        print(f"Built {len(self.relationships)} relationships")
        return self.relationships
    
    def _build_jury_instruction_relationships(self, instruction: LegalDocument):
        """Build relationships for a jury instruction."""
        # 1. Instructions cite statutes (implements relationship)
        for statute_ref in instruction.statutes_cited:
            statute_id = f"statute_{statute_ref}"
            if statute_id in self.documents:
                context = self._find_context(instruction.content, statute_ref)
                
                relationship = LegalRelationship(
                    source_id=instruction.doc_id,
                    source_type="jury_instruction",
                    target_id=statute_id,
                    target_type="statute",
                    relationship_type="implements_statute",
                    confidence=0.9,  # High confidence for explicit citations
                    context=context,
                    metadata={
                        'statute_section': statute_ref,
                        'instruction_chapter': instruction.chapter
                    }
                )
                self.relationships.append(relationship)
        
        # 2. Instructions in same chapter are related
        for other_doc_id, other_doc in self.documents.items():
            if (other_doc.doc_type == "jury_instruction" and 
                other_doc.doc_id != instruction.doc_id and
                other_doc.chapter == instruction.chapter):
                
                relationship = LegalRelationship(
                    source_id=instruction.doc_id,
                    source_type="jury_instruction",
                    target_id=other_doc.doc_id,
                    target_type="jury_instruction",
                    relationship_type="related_instruction",
                    confidence=0.7,
                    context=f"Same chapter: {instruction.metadata.get('chapter_title', '')}",
                    metadata={'shared_chapter': instruction.chapter}
                )
                self.relationships.append(relationship)
    
    def _build_court_opinion_relationships(self, opinion: LegalDocument):
        """Build relationships for a court opinion."""
        # 1. Opinions cite statutes
        for statute_ref in opinion.statutes_cited:
            statute_id = f"statute_{statute_ref}"
            if statute_id in self.documents:
                context = self._find_context(opinion.content, statute_ref)
                
                relationship = LegalRelationship(
                    source_id=opinion.doc_id,
                    source_type="court_opinion",
                    target_id=statute_id,
                    target_type="statute",
                    relationship_type="interprets_statute",
                    confidence=0.8,
                    context=context,
                    metadata={
                        'statute_section': statute_ref,
                        'court': opinion.metadata.get('court', '')
                    }
                )
                self.relationships.append(relationship)
        
        # 2. Find jury instructions that implement the same statutes
        for statute_ref in opinion.statutes_cited:
            for doc_id, doc in self.documents.items():
                if (doc.doc_type == "jury_instruction" and 
                    statute_ref in doc.statutes_cited):
                    
                    relationship = LegalRelationship(
                        source_id=opinion.doc_id,
                        source_type="court_opinion",
                        target_id=doc.doc_id,
                        target_type="jury_instruction",
                        relationship_type="provides_precedent",
                        confidence=0.6,
                        context=f"Both reference § {statute_ref}",
                        metadata={'shared_statute': statute_ref}
                    )
                    self.relationships.append(relationship)
    
    def _build_statute_relationships(self, statute: LegalDocument):
        """Build relationships for a statute."""
        # 1. Statutes cite other statutes
        for other_statute_ref in statute.statutes_cited:
            other_statute_id = f"statute_{other_statute_ref}"
            if other_statute_id in self.documents and other_statute_id != statute.doc_id:
                context = self._find_context(statute.content, other_statute_ref)
                
                relationship = LegalRelationship(
                    source_id=statute.doc_id,
                    source_type="statute",
                    target_id=other_statute_id,
                    target_type="statute",
                    relationship_type="references_statute",
                    confidence=0.8,
                    context=context,
                    metadata={'referenced_section': other_statute_ref}
                )
                self.relationships.append(relationship)
    
    def _find_context(self, text: str, reference: str, context_length: int = 100) -> str:
        """Find context around a reference in text."""
        # Look for the reference in the text
        pattern = re.escape(reference)
        match = re.search(pattern, text, re.IGNORECASE)
        
        if match:
            start = max(0, match.start() - context_length // 2)
            end = min(len(text), match.end() + context_length // 2)
            return text[start:end].strip()
        
        return f"References {reference}"
    
    def get_related_documents(self, doc_id: str, max_results: int = 10) -> List[Tuple[LegalDocument, str, float]]:
        """Get documents related to the given document ID."""
        related = []
        
        for relationship in self.relationships:
            if relationship.source_id == doc_id:
                target_doc = self.documents.get(relationship.target_id)
                if target_doc:
                    related.append((target_doc, relationship.relationship_type, relationship.confidence))
            elif relationship.target_id == doc_id:
                source_doc = self.documents.get(relationship.source_id)
                if source_doc:
                    # Reverse the relationship type for backward links
                    reverse_type = self._reverse_relationship_type(relationship.relationship_type)
                    related.append((source_doc, reverse_type, relationship.confidence))
        
        # Sort by confidence and limit results
        related.sort(key=lambda x: x[2], reverse=True)
        return related[:max_results]
    
    def _reverse_relationship_type(self, relationship_type: str) -> str:
        """Get the reverse of a relationship type."""
        reverses = {
            "implements_statute": "implemented_by_instruction",
            "interprets_statute": "interpreted_by_opinion",
            "references_statute": "referenced_by_statute",
            "provides_precedent": "has_precedent",
            "related_instruction": "related_instruction",
        }
        return reverses.get(relationship_type, f"reverse_{relationship_type}")
    
    def generate_summary_report(self) -> Dict:
        """Generate a summary report of the relationship mapping."""
        doc_counts = defaultdict(int)
        relationship_counts = defaultdict(int)
        
        for doc in self.documents.values():
            doc_counts[doc.doc_type] += 1
        
        for rel in self.relationships:
            relationship_counts[rel.relationship_type] += 1
        
        # Find most connected documents
        connection_counts = defaultdict(int)
        for rel in self.relationships:
            connection_counts[rel.source_id] += 1
            connection_counts[rel.target_id] += 1
        
        most_connected = sorted(connection_counts.items(), key=lambda x: x[1], reverse=True)[:10]
        
        return {
            "document_counts": dict(doc_counts),
            "total_documents": len(self.documents),
            "relationship_counts": dict(relationship_counts), 
            "total_relationships": len(self.relationships),
            "most_connected_documents": [
                {
                    "doc_id": doc_id,
                    "connections": count,
                    "title": self.documents[doc_id].title if doc_id in self.documents else "Unknown"
                }
                for doc_id, count in most_connected
            ],
            "coverage": {
                "statutes_with_instructions": len([
                    doc for doc in self.documents.values()
                    if doc.doc_type == "statute" and any(
                        rel.target_id == doc.doc_id and rel.source_type == "jury_instruction"
                        for rel in self.relationships
                    )
                ]),
                "instructions_with_precedent": len([
                    doc for doc in self.documents.values()
                    if doc.doc_type == "jury_instruction" and any(
                        rel.target_id == doc.doc_id and rel.source_type == "court_opinion"
                        for rel in self.relationships
                    )
                ])
            }
        }
    
    def save_relationships(self, output_file: Path):
        """Save relationships to JSON file."""
        output_file.parent.mkdir(parents=True, exist_ok=True)
        
        data = {
            "generated_at": datetime.now().isoformat(),
            "total_documents": len(self.documents),
            "total_relationships": len(self.relationships),
            "relationships": [asdict(rel) for rel in self.relationships]
        }
        
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        
        print(f"Saved {len(self.relationships)} relationships to {output_file}")


def main():
    """Main execution function."""
    import argparse
    
    parser = argparse.ArgumentParser(description='Build legal document relationships')
    parser.add_argument('--statutes', type=Path, 
                       default='data/fl_statutes_flat.json',
                       help='Path to statutes JSON file')
    parser.add_argument('--instructions', type=Path,
                       default='data/jury_instructions/criminal_instructions.json',
                       help='Path to jury instructions JSON file')
    parser.add_argument('--opinions', type=Path,
                       default='data/opinions',
                       help='Directory containing court opinion files')
    parser.add_argument('--output', type=Path,
                       default='data/relationships/legal_relationships.json',
                       help='Output relationships file')
    parser.add_argument('--report', action='store_true',
                       help='Generate summary report')
    
    args = parser.parse_args()
    
    # Initialize mapper and load data
    mapper = LegalRelationshipMapper()
    
    # Load all document types
    mapper.load_statutes(args.statutes)
    mapper.load_jury_instructions(args.instructions)
    mapper.load_court_opinions(args.opinions)
    
    # Build relationships
    relationships = mapper.build_relationships()
    
    # Save results
    mapper.save_relationships(args.output)
    
    if args.report:
        # Generate and display summary report
        report = mapper.generate_summary_report()
        print("\n=== RELATIONSHIP MAPPING SUMMARY ===")
        print(f"Total documents: {report['total_documents']}")
        print(f"  - Statutes: {report['document_counts'].get('statute', 0)}")
        print(f"  - Jury Instructions: {report['document_counts'].get('jury_instruction', 0)}")
        print(f"  - Court Opinions: {report['document_counts'].get('court_opinion', 0)}")
        print(f"\nTotal relationships: {report['total_relationships']}")
        for rel_type, count in report['relationship_counts'].items():
            print(f"  - {rel_type}: {count}")
        
        print(f"\nCoverage:")
        print(f"  - Statutes with jury instructions: {report['coverage']['statutes_with_instructions']}")
        print(f"  - Instructions with court precedent: {report['coverage']['instructions_with_precedent']}")
        
        print(f"\nMost connected documents:")
        for doc_info in report['most_connected_documents'][:5]:
            print(f"  - {doc_info['doc_id']}: {doc_info['connections']} connections")
            print(f"    Title: {doc_info['title'][:80]}...")


if __name__ == "__main__":
    main()