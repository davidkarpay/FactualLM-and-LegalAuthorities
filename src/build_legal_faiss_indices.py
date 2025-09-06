#!/usr/bin/env python3
"""
FAISS Index Builder for All Florida Legal Document Types

Creates optimized FAISS indices for:
- Jury Instructions (19 documents) 
- Criminal Procedure Rules (94 documents)
- Enhanced integration with existing Statutes (24,745) and Opinions (74)

Uses consistent E5-small-v2 embeddings (384-dim) for unified search capability.
"""

import json
import math
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple
import hashlib
import re

import faiss
import numpy as np
import torch
from rich.console import Console
from rich.progress import Progress, TaskID
from sentence_transformers import SentenceTransformer

console = Console()


class LegalDocument:
    """Unified representation of any legal document for FAISS indexing."""
    
    def __init__(self, doc_id: str, doc_type: str, title: str, content: str, 
                 metadata: Dict[str, Any], embedding_text: str = None):
        self.doc_id = doc_id
        self.doc_type = doc_type  # 'statute', 'opinion', 'jury_instruction', 'criminal_rule'
        self.title = title
        self.content = content
        self.metadata = metadata
        self.embedding_text = embedding_text or self._prepare_embedding_text()
    
    def _prepare_embedding_text(self) -> str:
        """Prepare optimized text for embedding generation."""
        # Combine title and content with legal-specific enhancement
        text_parts = []
        
        # Always include title for better matching
        if self.title:
            text_parts.append(self.title)
        
        # Add document type context
        doc_type_context = {
            'jury_instruction': 'Florida Criminal Jury Instruction',
            'criminal_rule': 'Florida Rule of Criminal Procedure', 
            'statute': 'Florida Statute',
            'opinion': 'Florida Court Opinion'
        }
        context = doc_type_context.get(self.doc_type, '')
        if context:
            text_parts.append(context)
        
        # Add main content (truncated for embedding model limits)
        if self.content:
            # E5-small-v2 has 512 token limit, aim for ~400 tokens (~1600 chars)
            max_content_length = 1400  # Leave room for title and context
            content = self.content[:max_content_length]
            text_parts.append(content)
        
        # Add legal metadata for better matching
        if self.doc_type == 'jury_instruction':
            if self.metadata.get('statutes_referenced'):
                statutes = ', '.join(self.metadata['statutes_referenced'][:3])
                text_parts.append(f"References statutes: {statutes}")
        elif self.doc_type == 'criminal_rule':
            if self.metadata.get('cross_references'):
                refs = ', '.join(self.metadata['cross_references'][:3])
                text_parts.append(f"Cross-references: {refs}")
        
        return ' | '.join(text_parts)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        return {
            'doc_id': self.doc_id,
            'doc_type': self.doc_type,
            'title': self.title,
            'content': self.content,
            'metadata': self.metadata,
            'embedding_text': self.embedding_text
        }


class LegalFAISSBuilder:
    """Builds FAISS indices for all legal document types."""
    
    def __init__(self, model_name: str = "intfloat/e5-small-v2"):
        self.model_name = model_name
        self.model = None
        self.documents: Dict[str, List[LegalDocument]] = {
            'jury_instructions': [],
            'criminal_rules': []
        }
        
        # Detect optimal device and batch size (match existing system)
        self.device = self._detect_device()
        self.batch_size = 128 if self.device == "mps" else 64
        
        console.print(f"[blue]Initializing FAISS builder: {self.model_name}[/blue]")
        console.print(f"[blue]Device: {self.device}, Batch size: {self.batch_size}[/blue]")
    
    def _detect_device(self) -> str:
        """Detect optimal computing device (match existing system)."""
        if torch.cuda.is_available():
            return "cuda"
        elif torch.backends.mps.is_available():
            return "mps"
        else:
            return "cpu"
    
    def load_model(self):
        """Load the embedding model."""
        console.print(f"[blue]Loading embedding model: {self.model_name}[/blue]")
        
        # Set environment variables to match existing system
        import os
        os.environ["TOKENIZERS_PARALLELISM"] = "false"
        os.environ["OMP_NUM_THREADS"] = "1"
        os.environ["MKL_NUM_THREADS"] = "1"
        
        self.model = SentenceTransformer(self.model_name, device=self.device)
        console.print(f"[green]Model loaded successfully[/green]")
    
    def load_jury_instructions(self, instructions_file: Path):
        """Load and process jury instructions for FAISS indexing."""
        console.print(f"[blue]Loading jury instructions from {instructions_file}[/blue]")
        
        if not instructions_file.exists():
            console.print(f"[red]File not found: {instructions_file}[/red]")
            return
        
        with open(instructions_file, 'r') as f:
            instructions_data = json.load(f)
        
        for instruction in instructions_data:
            # Create main instruction document
            doc_id = f"jury_{instruction['instruction_id']}"
            
            # Prepare enhanced content
            content_parts = [instruction.get('full_text', '')]
            
            # Add instruction elements if available
            if instruction.get('elements'):
                content_parts.append("Elements: " + ' '.join(instruction['elements']))
            
            # Add jury text (what's read to jury)
            if instruction.get('jury_text'):
                content_parts.append("Jury text: " + ' '.join(instruction['jury_text']))
            
            enhanced_content = '\n\n'.join(content_parts)
            
            doc = LegalDocument(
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
                    'source_url': instruction.get('source_url')
                }
            )
            
            self.documents['jury_instructions'].append(doc)
        
        console.print(f"[green]Loaded {len(self.documents['jury_instructions'])} jury instructions[/green]")
    
    def load_criminal_procedure_rules(self, rules_file: Path):
        """Load and process criminal procedure rules for FAISS indexing."""
        console.print(f"[blue]Loading criminal procedure rules from {rules_file}[/blue]")
        
        if not rules_file.exists():
            console.print(f"[red]File not found: {rules_file}[/red]")
            return
        
        with open(rules_file, 'r') as f:
            rules_data = json.load(f)
        
        for rule in rules_data:
            # Create main rule document
            rule_number = rule.get('rule_number', 'unknown')
            doc_id = f"rule_{rule_number}"
            
            # For longer rules, consider chunking
            content = rule.get('full_text', '')
            
            # If rule is very long (>5000 chars), chunk it
            if len(content) > 5000:
                chunks = self._chunk_rule_content(content, rule_number)
                
                for i, chunk_content in enumerate(chunks):
                    chunk_doc_id = f"{doc_id}_chunk_{i}"
                    
                    chunk_doc = LegalDocument(
                        doc_id=chunk_doc_id,
                        doc_type='criminal_rule',
                        title=f"Rule {rule_number}: {rule.get('rule_title', 'Untitled')} (Part {i+1})",
                        content=chunk_content,
                        metadata={
                            'rule_number': rule_number,
                            'rule_title': rule.get('rule_title'),
                            'section_title': rule.get('section_title'),
                            'effective_date': rule.get('effective_date'),
                            'cross_references': rule.get('cross_references', []),
                            'source_url': rule.get('source_url'),
                            'chunk_index': i,
                            'is_chunked': True
                        }
                    )
                    
                    self.documents['criminal_rules'].append(chunk_doc)
            else:
                # Single document for shorter rules
                doc = LegalDocument(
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
                        'is_chunked': False
                    }
                )
                
                self.documents['criminal_rules'].append(doc)
        
        console.print(f"[green]Loaded {len(self.documents['criminal_rules'])} criminal rule documents[/green]")
    
    def _chunk_rule_content(self, content: str, rule_number: str) -> List[str]:
        """Intelligently chunk long rule content."""
        # Try to split on legal subsections first
        subsection_pattern = r'\n\s*\(([a-z]|\d+)\)\s+'
        parts = re.split(subsection_pattern, content)
        
        chunks = []
        current_chunk = ""
        max_chunk_size = 3000  # Target chunk size
        
        for i, part in enumerate(parts):
            if i == 0:  # First part (before any subsection)
                current_chunk = part.strip()
                continue
            
            if i % 2 == 1:  # This is a subsection label
                subsection_label = f"({part})"
                continue
            else:  # This is subsection content
                subsection_content = f"\n{subsection_label} {part.strip()}"
                
                if len(current_chunk) + len(subsection_content) > max_chunk_size:
                    # Save current chunk and start new one
                    if current_chunk.strip():
                        chunks.append(current_chunk.strip())
                    current_chunk = f"Rule {rule_number} (continued){subsection_content}"
                else:
                    current_chunk += subsection_content
        
        # Add final chunk
        if current_chunk.strip():
            chunks.append(current_chunk.strip())
        
        # If no good splitting found, use simple character chunking
        if len(chunks) <= 1:
            chunks = []
            words = content.split()
            current_chunk = f"Rule {rule_number}: "
            
            for word in words:
                if len(current_chunk) + len(word) + 1 > max_chunk_size:
                    chunks.append(current_chunk.strip())
                    current_chunk = f"Rule {rule_number} (continued): {word}"
                else:
                    current_chunk += f" {word}"
            
            if current_chunk.strip():
                chunks.append(current_chunk.strip())
        
        return chunks
    
    def build_faiss_index(self, doc_type: str, output_dir: Path) -> Tuple[faiss.Index, List[Dict]]:
        """Build FAISS index for specified document type."""
        if not self.model:
            self.load_model()
        
        documents = self.documents.get(doc_type, [])
        if not documents:
            console.print(f"[yellow]No documents found for type: {doc_type}[/yellow]")
            return None, []
        
        output_dir.mkdir(parents=True, exist_ok=True)
        
        console.print(f"[blue]Building FAISS index for {len(documents)} {doc_type} documents[/blue]")
        
        # Extract embedding texts
        embedding_texts = [doc.embedding_text for doc in documents]
        
        # Generate embeddings with progress tracking
        with Progress() as progress:
            task = progress.add_task(f"Generating embeddings for {doc_type}...", total=len(embedding_texts))
            
            embeddings = self.model.encode(
                embedding_texts,
                batch_size=self.batch_size,
                show_progress_bar=False,  # We have our own progress bar
                convert_to_numpy=True,
                normalize_embeddings=True  # Match existing system
            )
            
            progress.update(task, completed=len(embedding_texts))
        
        # Build FAISS index (use same type as existing system)
        dimension = embeddings.shape[1]
        index = faiss.IndexFlatIP(dimension)  # Inner product for normalized vectors
        index.add(embeddings.astype('float32'))
        
        # Save index
        index_file = output_dir / "index.faiss"
        faiss.write_index(index, str(index_file))
        
        # Save document metadata
        documents_file = output_dir / "documents.jsonl"
        with open(documents_file, 'w') as f:
            for doc in documents:
                f.write(json.dumps(doc.to_dict()) + '\n')
        
        # Save document IDs (for compatibility with existing system)
        ids_file = output_dir / "ids.jsonl"
        with open(ids_file, 'w') as f:
            for doc in documents:
                f.write(doc.doc_id + '\n')
        
        # Save metadata (match existing system format)
        meta = {
            "model": self.model_name,
            "dim": dimension,
            "normalize": True,
            "device": self.device,
            "max_seq_len": 512,  # E5-small-v2 limit
            "count": len(documents),
            "created_at": datetime.now(timezone.utc).isoformat(),
            "source": doc_type,
            "version": "1.0"
        }
        
        meta_file = output_dir / "meta.json"
        with open(meta_file, 'w') as f:
            json.dump(meta, f, indent=2)
        
        console.print(f"[green]✓ Built {doc_type} FAISS index: {len(documents)} documents[/green]")
        console.print(f"[green]  Saved to: {output_dir}[/green]")
        
        return index, [doc.to_dict() for doc in documents]
    
    def build_all_indices(self, base_output_dir: Path = Path("data/faiss_legal")):
        """Build FAISS indices for all legal document types."""
        console.print("[bold blue]Building FAISS indices for all legal document types[/bold blue]")
        
        results = {}
        
        # Build jury instructions index
        if self.documents['jury_instructions']:
            jury_output_dir = base_output_dir / "jury_instructions"
            jury_index, jury_docs = self.build_faiss_index('jury_instructions', jury_output_dir)
            results['jury_instructions'] = {
                'index': jury_index,
                'documents': jury_docs,
                'output_dir': jury_output_dir
            }
        
        # Build criminal rules index
        if self.documents['criminal_rules']:
            rules_output_dir = base_output_dir / "criminal_rules"
            rules_index, rules_docs = self.build_faiss_index('criminal_rules', rules_output_dir)
            results['criminal_rules'] = {
                'index': rules_index,
                'documents': rules_docs,
                'output_dir': rules_output_dir
            }
        
        console.print(f"[bold green]✓ All FAISS indices built successfully![/bold green]")
        console.print(f"[green]Total document types indexed: {len(results)}[/green]")
        
        return results


def main():
    """Main execution function."""
    import argparse
    
    parser = argparse.ArgumentParser(description='Build FAISS indices for legal documents')
    parser.add_argument('--instructions', type=Path,
                       default='data/jury_instructions/criminal_instructions.json',
                       help='Jury instructions JSON file')
    parser.add_argument('--rules', type=Path,
                       default='data/criminal_procedure_rules/parsed_rules.json',
                       help='Criminal procedure rules JSON file')
    parser.add_argument('--output', type=Path,
                       default='data/faiss_legal',
                       help='Base output directory for FAISS indices')
    parser.add_argument('--model', default='intfloat/e5-small-v2',
                       help='Embedding model to use')
    
    args = parser.parse_args()
    
    # Build the FAISS indices
    builder = LegalFAISSBuilder(model_name=args.model)
    
    # Load documents
    builder.load_jury_instructions(args.instructions)
    builder.load_criminal_procedure_rules(args.rules)
    
    # Build all indices
    results = builder.build_all_indices(args.output)
    
    # Print summary
    console.print(f"\n[bold green]FAISS Index Build Complete![/bold green]")
    for doc_type, result in results.items():
        count = len(result['documents'])
        output_dir = result['output_dir']
        console.print(f"[green]  {doc_type}: {count} documents → {output_dir}[/green]")
    
    console.print(f"\n[blue]Next steps:[/blue]")
    console.print(f"[blue]  1. Test indices with search queries[/blue]")
    console.print(f"[blue]  2. Build unified search interface[/blue]") 
    console.print(f"[blue]  3. Integrate with RAG system[/blue]")


if __name__ == "__main__":
    main()