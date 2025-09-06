#!/usr/bin/env python3
"""
Embedding-Ready Index Creator for Florida Legal Documents

Prepares jury instructions and criminal procedure rules for FAISS indexing
by creating structured document representations that can be embedded when
proper libraries (faiss, sentence-transformers) are available.

Creates the same directory structure and metadata format as existing FAISS indices.
"""

import json
import re
import hashlib
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Dict, Any, Tuple


class EmbeddingReadyDocument:
    """Document prepared for embedding generation."""
    
    def __init__(self, doc_id: str, doc_type: str, title: str, content: str, 
                 metadata: Dict[str, Any]):
        self.doc_id = doc_id
        self.doc_type = doc_type  # 'jury_instruction', 'criminal_rule'
        self.title = title
        self.content = content
        self.metadata = metadata
        self.embedding_text = self._prepare_embedding_text()
        self.text_hash = hashlib.md5(self.embedding_text.encode()).hexdigest()
    
    def _prepare_embedding_text(self) -> str:
        """Prepare optimized text for embedding generation."""
        text_parts = []
        
        # Always include title for better matching
        if self.title:
            text_parts.append(self.title)
        
        # Add document type context for better classification
        if self.doc_type == 'jury_instruction':
            text_parts.append('Florida Criminal Jury Instruction')
        elif self.doc_type == 'criminal_rule':
            text_parts.append('Florida Rule of Criminal Procedure')
        
        # Add main content (truncated for E5-small-v2's 512 token limit)
        if self.content:
            # Aim for ~400 tokens (~1600 chars) to leave room for title and context
            max_content_length = 1400
            content = self.content[:max_content_length]
            if len(self.content) > max_content_length:
                content += "..."
            text_parts.append(content)
        
        # Add legal metadata for enhanced matching
        if self.doc_type == 'jury_instruction':
            statutes_ref = self.metadata.get('statutes_referenced', [])
            if statutes_ref:
                statutes = ', '.join(statutes_ref[:3])
                text_parts.append(f"References statutes: {statutes}")
                
            elements = self.metadata.get('elements', [])
            if elements:
                elements_text = ' '.join(elements[:2])  # First 2 elements
                text_parts.append(f"Elements: {elements_text}")
                
        elif self.doc_type == 'criminal_rule':
            cross_refs = self.metadata.get('cross_references', [])
            if cross_refs:
                refs = ', '.join(cross_refs[:3])
                text_parts.append(f"Cross-references: {refs}")
                
            section = self.metadata.get('section_title', '')
            if section and section != 'General Provisions':
                text_parts.append(f"Section: {section}")
        
        return ' | '.join(text_parts)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        return {
            'doc_id': self.doc_id,
            'doc_type': self.doc_type,
            'title': self.title,
            'content': self.content,
            'metadata': self.metadata,
            'embedding_text': self.embedding_text,
            'text_hash': self.text_hash,
            'char_length': len(self.embedding_text),
            'estimated_tokens': len(self.embedding_text) // 4  # Rough estimate
        }


class EmbeddingReadyIndexCreator:
    """Creates embedding-ready indices for legal documents."""
    
    def __init__(self):
        self.documents: Dict[str, List[EmbeddingReadyDocument]] = {
            'jury_instructions': [],
            'criminal_rules': []
        }
    
    def load_jury_instructions(self, instructions_file: Path):
        """Load and prepare jury instructions for embedding."""
        print(f"Loading jury instructions from {instructions_file}")
        
        if not instructions_file.exists():
            print(f"Error: {instructions_file} not found")
            return
        
        with open(instructions_file, 'r') as f:
            instructions_data = json.load(f)
        
        for instruction in instructions_data:
            # Create main instruction document
            doc_id = f"jury_{instruction['instruction_id']}"
            
            # Enhance content with instruction-specific elements
            content_parts = [instruction.get('full_text', '')]
            
            # Add elements as separate content
            if instruction.get('elements'):
                elements_text = '\n'.join([f"Element: {elem}" for elem in instruction['elements']])
                content_parts.append(elements_text)
            
            # Add jury text (what's actually read to the jury)
            if instruction.get('jury_text'):
                jury_content = '\n'.join([f"Jury text: {text}" for text in instruction['jury_text']])
                content_parts.append(jury_content)
            
            # Add judge directions
            if instruction.get('judge_directions'):
                judge_content = '\n'.join([f"Judge direction: {dir}" for dir in instruction['judge_directions']])
                content_parts.append(judge_content)
            
            enhanced_content = '\n\n'.join(content_parts)
            
            doc = EmbeddingReadyDocument(
                doc_id=doc_id,
                doc_type='jury_instruction',
                title=f"Instruction {instruction['instruction_id']}: {instruction.get('title', 'Untitled')}",
                content=enhanced_content,
                metadata={
                    'instruction_id': instruction['instruction_id'],
                    'chapter': instruction.get('chapter'),
                    'chapter_title': instruction.get('chapter_title'),
                    'statutes_referenced': instruction.get('statutes_referenced', []),
                    'elements': instruction.get('elements', []),
                    'jury_text': instruction.get('jury_text', []),
                    'judge_directions': instruction.get('judge_directions', []),
                    'variables': instruction.get('variables', []),
                    'source_url': instruction.get('source_url'),
                    'legal_citations': self._extract_legal_citations(enhanced_content)
                }
            )
            
            self.documents['jury_instructions'].append(doc)
        
        print(f"✓ Prepared {len(self.documents['jury_instructions'])} jury instructions for embedding")
    
    def load_criminal_procedure_rules(self, rules_file: Path):
        """Load and prepare criminal procedure rules for embedding."""
        print(f"Loading criminal procedure rules from {rules_file}")
        
        if not rules_file.exists():
            print(f"Error: {rules_file} not found")
            return
        
        with open(rules_file, 'r') as f:
            rules_data = json.load(f)
        
        for rule in rules_data:
            rule_number = rule.get('rule_number', 'unknown')
            content = rule.get('full_text', '')
            
            # For very long rules (>6000 chars), create chunks
            if len(content) > 6000:
                chunks = self._intelligent_chunk_rule(content, rule_number, rule)
                
                for i, (chunk_content, chunk_title) in enumerate(chunks):
                    chunk_doc_id = f"rule_{rule_number}_chunk_{i}"
                    
                    chunk_doc = EmbeddingReadyDocument(
                        doc_id=chunk_doc_id,
                        doc_type='criminal_rule',
                        title=chunk_title,
                        content=chunk_content,
                        metadata={
                            'rule_number': rule_number,
                            'rule_title': rule.get('rule_title'),
                            'section_title': rule.get('section_title'),
                            'effective_date': rule.get('effective_date'),
                            'cross_references': rule.get('cross_references', []),
                            'source_url': rule.get('source_url'),
                            'chunk_index': i,
                            'total_chunks': len(chunks),
                            'is_chunked': True,
                            'legal_citations': self._extract_legal_citations(chunk_content)
                        }
                    )
                    
                    self.documents['criminal_rules'].append(chunk_doc)
            else:
                # Single document for shorter rules
                doc_id = f"rule_{rule_number}"
                
                doc = EmbeddingReadyDocument(
                    doc_id=doc_id,
                    doc_type='criminal_rule',
                    title=f"Rule {rule_number}: {rule.get('rule_title', 'Untitled')}",
                    content=content,
                    metadata={
                        'rule_number': rule_number,
                        'rule_title': rule.get('rule_title'),
                        'section_title': rule.get('section_title'),
                        'effective_date': rule.get('effective_date'),
                        'cross_references': rule.get('cross_references', []),
                        'source_url': rule.get('source_url'),
                        'is_chunked': False,
                        'legal_citations': self._extract_legal_citations(content)
                    }
                )
                
                self.documents['criminal_rules'].append(doc)
        
        print(f"✓ Prepared {len(self.documents['criminal_rules'])} criminal rule documents for embedding")
    
    def _intelligent_chunk_rule(self, content: str, rule_number: str, rule_data: Dict) -> List[Tuple[str, str]]:
        """Intelligently chunk long rules into embedding-sized pieces."""
        chunks = []
        
        # Try to split on subsections first (a), (b), (c) etc.
        subsection_pattern = r'\n\s*\(([a-z]|\d+)\)\s+'
        parts = re.split(subsection_pattern, content, flags=re.IGNORECASE)
        
        if len(parts) > 3:  # We found subsections
            current_chunk = ""
            max_chunk_size = 4000  # Target chunk size
            
            # Start with rule header
            rule_header = f"Rule {rule_number}: {rule_data.get('rule_title', '')}\n"
            current_chunk = rule_header + parts[0].strip()
            
            for i in range(1, len(parts), 2):
                if i + 1 < len(parts):
                    subsection_label = f"({parts[i]})"
                    subsection_content = parts[i + 1].strip()
                    subsection_text = f"\n\n{subsection_label} {subsection_content}"
                    
                    if len(current_chunk) + len(subsection_text) > max_chunk_size:
                        # Save current chunk
                        chunk_title = f"Rule {rule_number}: {rule_data.get('rule_title', '')} (Part {len(chunks) + 1})"
                        chunks.append((current_chunk.strip(), chunk_title))
                        
                        # Start new chunk
                        current_chunk = rule_header + f"(continued from Part {len(chunks)})" + subsection_text
                    else:
                        current_chunk += subsection_text
            
            # Add final chunk
            if current_chunk.strip():
                chunk_title = f"Rule {rule_number}: {rule_data.get('rule_title', '')} (Part {len(chunks) + 1})"
                chunks.append((current_chunk.strip(), chunk_title))
        
        else:
            # No clear subsections, use paragraph-based chunking
            paragraphs = [p.strip() for p in content.split('\n\n') if p.strip()]
            current_chunk = f"Rule {rule_number}: {rule_data.get('rule_title', '')}\n\n"
            max_chunk_size = 4000
            
            for para in paragraphs:
                if len(current_chunk) + len(para) + 2 > max_chunk_size:
                    # Save current chunk
                    chunk_title = f"Rule {rule_number}: {rule_data.get('rule_title', '')} (Part {len(chunks) + 1})"
                    chunks.append((current_chunk.strip(), chunk_title))
                    
                    # Start new chunk
                    current_chunk = f"Rule {rule_number} (continued): {para}\n\n"
                else:
                    current_chunk += f"{para}\n\n"
            
            # Add final chunk
            if current_chunk.strip():
                chunk_title = f"Rule {rule_number}: {rule_data.get('rule_title', '')} (Part {len(chunks) + 1})"
                chunks.append((current_chunk.strip(), chunk_title))
        
        return chunks if chunks else [(content, f"Rule {rule_number}: {rule_data.get('rule_title', '')}")]
    
    def _extract_legal_citations(self, text: str) -> List[str]:
        """Extract legal citations from text."""
        citations = []
        
        # Florida Statute references
        statute_pattern = r'\b(\d{1,4}\.\d{2,4}(?:\(\d+\))?(?:\([a-z]+\))?)\b'
        statute_refs = re.findall(statute_pattern, text)
        citations.extend([f"§ {ref}" for ref in statute_refs])
        
        # Rule references
        rule_pattern = r'\b[Rr]ule\s+(\d+\.\d+)\b'
        rule_refs = re.findall(rule_pattern, text)
        citations.extend([f"Rule {ref}" for ref in rule_refs])
        
        # Case citations (basic pattern)
        case_pattern = r'\b(\d+)\s+(So\.|So\s+2d|So\s+3d|Fla\.|F\.)\s*(\d+)\b'
        case_refs = re.findall(case_pattern, text, re.IGNORECASE)
        citations.extend([f"{vol} {reporter} {page}" for vol, reporter, page in case_refs])
        
        return list(set(citations))  # Remove duplicates
    
    def create_embedding_ready_indices(self, base_output_dir: Path = Path("data/faiss_legal")):
        """Create embedding-ready index structures."""
        print("\n=== Creating Embedding-Ready Legal Indices ===")
        
        results = {}
        
        # Create jury instructions index structure
        if self.documents['jury_instructions']:
            jury_output_dir = base_output_dir / "jury_instructions"
            jury_result = self._create_index_structure('jury_instructions', jury_output_dir)
            results['jury_instructions'] = jury_result
        
        # Create criminal rules index structure
        if self.documents['criminal_rules']:
            rules_output_dir = base_output_dir / "criminal_rules"
            rules_result = self._create_index_structure('criminal_rules', rules_output_dir)
            results['criminal_rules'] = rules_result
        
        # Create unified metadata
        self._create_unified_metadata(base_output_dir, results)
        
        print(f"\n✓ All embedding-ready indices created successfully!")
        print(f"Total document types prepared: {len(results)}")
        
        return results
    
    def _create_index_structure(self, doc_type: str, output_dir: Path) -> Dict[str, Any]:
        """Create index directory structure and files."""
        output_dir.mkdir(parents=True, exist_ok=True)
        
        documents = self.documents[doc_type]
        
        print(f"\nCreating {doc_type} index structure ({len(documents)} documents)")
        
        # Save embedding-ready documents
        documents_file = output_dir / "documents.jsonl"
        with open(documents_file, 'w') as f:
            for doc in documents:
                f.write(json.dumps(doc.to_dict()) + '\n')
        
        # Save document IDs (for FAISS compatibility)
        ids_file = output_dir / "ids.jsonl"
        with open(ids_file, 'w') as f:
            for doc in documents:
                f.write(doc.doc_id + '\n')
        
        # Save embedding texts separately (for easy batch processing)
        embedding_texts_file = output_dir / "embedding_texts.jsonl"
        with open(embedding_texts_file, 'w') as f:
            for doc in documents:
                f.write(json.dumps({
                    'doc_id': doc.doc_id,
                    'text': doc.embedding_text,
                    'tokens_estimate': len(doc.embedding_text) // 4
                }) + '\n')
        
        # Create metadata file (compatible with existing FAISS structure)
        meta = {
            "model": "intfloat/e5-small-v2",  # Target model
            "dim": 384,  # E5-small-v2 dimensions
            "normalize": True,
            "device": "auto",
            "max_seq_len": 512,  # E5-small-v2 limit
            "count": len(documents),
            "created_at": datetime.now(timezone.utc).isoformat(),
            "source": doc_type,
            "version": "1.0",
            "status": "embedding_ready",  # Indicates needs embedding generation
            "total_chars": sum(len(doc.embedding_text) for doc in documents),
            "avg_chars_per_doc": sum(len(doc.embedding_text) for doc in documents) // len(documents)
        }
        
        meta_file = output_dir / "meta.json"
        with open(meta_file, 'w') as f:
            json.dump(meta, f, indent=2)
        
        # Create index generation script
        self._create_embedding_script(output_dir, doc_type)
        
        print(f"  ✓ {doc_type}: {len(documents)} documents prepared")
        print(f"    → {output_dir}")
        
        return {
            'doc_type': doc_type,
            'count': len(documents),
            'output_dir': output_dir,
            'documents': documents
        }
    
    def _create_embedding_script(self, output_dir: Path, doc_type: str):
        """Create a script to generate embeddings when libraries are available."""
        script_content = f'''#!/usr/bin/env python3
"""
FAISS Index Generator for {doc_type}

Run this script when faiss and sentence-transformers are available
to generate the actual FAISS index from the embedding-ready documents.
"""

import json
import faiss
import numpy as np
from pathlib import Path
from sentence_transformers import SentenceTransformer

def generate_faiss_index():
    output_dir = Path(__file__).parent
    
    print(f"Generating FAISS index for {doc_type}")
    
    # Load metadata
    with open(output_dir / "meta.json") as f:
        meta = json.load(f)
    
    # Load embedding texts
    texts = []
    doc_ids = []
    
    with open(output_dir / "embedding_texts.jsonl") as f:
        for line in f:
            data = json.loads(line)
            texts.append(data['text'])
            doc_ids.append(data['doc_id'])
    
    print(f"Loaded {{len(texts)}} texts for embedding")
    
    # Generate embeddings
    model = SentenceTransformer(meta['model'])
    embeddings = model.encode(
        texts,
        batch_size=64,
        show_progress_bar=True,
        convert_to_numpy=True,
        normalize_embeddings=True
    )
    
    print(f"Generated embeddings: {{embeddings.shape}}")
    
    # Create FAISS index
    dimension = embeddings.shape[1]
    index = faiss.IndexFlatIP(dimension)
    index.add(embeddings.astype('float32'))
    
    # Save FAISS index
    index_file = output_dir / "index.faiss"
    faiss.write_index(index, str(index_file))
    
    # Update metadata
    meta['status'] = 'indexed'
    meta['final_vector_count'] = len(embeddings)
    meta['indexed_at'] = datetime.now(timezone.utc).isoformat()
    
    with open(output_dir / "meta.json", 'w') as f:
        json.dump(meta, f, indent=2)
    
    print(f"✓ FAISS index created: {{len(embeddings)}} vectors")
    print(f"  Saved to: {{index_file}}")

if __name__ == "__main__":
    from datetime import datetime, timezone
    generate_faiss_index()
'''
        
        script_file = output_dir / "generate_faiss_index.py"
        with open(script_file, 'w') as f:
            f.write(script_content)
        
        # Make script executable
        import os
        os.chmod(script_file, 0o755)
    
    def _create_unified_metadata(self, base_output_dir: Path, results: Dict):
        """Create unified metadata for all legal document types."""
        unified_meta = {
            "created_at": datetime.now(timezone.utc).isoformat(),
            "version": "1.0",
            "embedding_model": "intfloat/e5-small-v2",
            "status": "embedding_ready",
            "document_types": {},
            "total_documents": 0,
            "indices_created": list(results.keys())
        }
        
        for doc_type, result in results.items():
            unified_meta["document_types"][doc_type] = {
                "count": result["count"],
                "output_dir": str(result["output_dir"]),
                "index_ready": True
            }
            unified_meta["total_documents"] += result["count"]
        
        # Add existing indices info
        unified_meta["existing_indices"] = {
            "statutes": {
                "count": 24745,
                "path": "data/faiss/",
                "status": "indexed"
            },
            "opinions": {
                "count": 74,
                "path": "data/opinions/faiss/",
                "status": "indexed"
            }
        }
        
        unified_meta_file = base_output_dir / "unified_meta.json"
        with open(unified_meta_file, 'w') as f:
            json.dump(unified_meta, f, indent=2)
        
        print(f"\n✓ Unified metadata created: {unified_meta_file}")


def main():
    """Main execution function."""
    import argparse
    
    parser = argparse.ArgumentParser(description='Create embedding-ready legal indices')
    parser.add_argument('--instructions', type=Path,
                       default='data/jury_instructions/criminal_instructions.json',
                       help='Jury instructions JSON file')
    parser.add_argument('--rules', type=Path,
                       default='data/criminal_procedure_rules/parsed_rules.json',
                       help='Criminal procedure rules JSON file')
    parser.add_argument('--output', type=Path,
                       default='data/faiss_legal',
                       help='Base output directory')
    
    args = parser.parse_args()
    
    # Create the embedding-ready indices
    creator = EmbeddingReadyIndexCreator()
    
    # Load documents
    creator.load_jury_instructions(args.instructions)
    creator.load_criminal_procedure_rules(args.rules)
    
    # Create embedding-ready indices
    results = creator.create_embedding_ready_indices(args.output)
    
    # Print final summary
    print(f"\n🎉 EMBEDDING-READY INDICES CREATED!")
    print(f"📊 Summary:")
    total_docs = sum(result['count'] for result in results.values())
    print(f"  Total documents prepared: {total_docs}")
    
    for doc_type, result in results.items():
        print(f"  {doc_type}: {result['count']} documents")
    
    print(f"\n📁 Output directory: {args.output}")
    print(f"\n🚀 Next steps:")
    print(f"  1. Install required libraries: pip install faiss-cpu sentence-transformers")
    print(f"  2. Run embedding generation scripts in each subdirectory")
    print(f"  3. Test unified search across all indices")


if __name__ == "__main__":
    main()