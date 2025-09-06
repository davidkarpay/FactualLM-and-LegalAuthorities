#!/usr/bin/env python3
"""
Unified FAISS index builder for Florida Legal Authorities.

Supports:
- Florida Statutes (existing)
- Court Opinions (existing)  
- Jury Instructions (new)

Creates a single searchable index across all document types.
"""

import json
import math
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Dict, Tuple, Any, Optional
import hashlib

import faiss
import numpy as np
import torch
from rich.console import Console
from rich.progress import track
from sentence_transformers import SentenceTransformer

console = Console()


class UnifiedDocument:
    """Unified document representation for indexing."""
    
    def __init__(self, doc_id: str, doc_type: str, title: str, content: str, 
                 metadata: Dict[str, Any]):
        self.doc_id = doc_id
        self.doc_type = doc_type  # 'statute', 'court_opinion', 'jury_instruction'
        self.title = title
        self.content = content
        self.metadata = metadata
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        return {
            'doc_id': self.doc_id,
            'doc_type': self.doc_type,
            'title': self.title,
            'content': self.content,
            'metadata': self.metadata
        }


class UnifiedIndexBuilder:
    """Builds a unified FAISS index from multiple legal document sources."""
    
    def __init__(self, model_name: str = "sentence-transformers/all-MiniLM-L6-v2"):
        self.model_name = model_name
        self.model = None
        self.documents: List[UnifiedDocument] = []
        
        # Detect optimal device and batch size
        self.device = self._detect_device()
        self.batch_size = 32 if self.device == "mps" else 16
        
        console.print(f"[blue]Using device: {self.device}, batch size: {self.batch_size}[/blue]")
    
    def _detect_device(self) -> str:
        """Detect optimal computing device."""
        if torch.cuda.is_available():
            return "cuda"
        elif torch.backends.mps.is_available():
            return "mps"
        else:
            return "cpu"
    
    def load_model(self):
        """Load the embedding model."""
        console.print(f"[blue]Loading model: {self.model_name}[/blue]")
        self.model = SentenceTransformer(self.model_name, device=self.device)
        console.print(f"[green]Model loaded successfully[/green]")
    
    def load_statutes(self, statutes_file: Path, max_docs: Optional[int] = None):
        """Load Florida Statutes from JSONL file."""
        console.print(f"[blue]Loading statutes from {statutes_file}[/blue]")
        
        if not statutes_file.exists():
            console.print(f"[yellow]Warning: {statutes_file} not found[/yellow]")
            return
        
        count = 0
        with open(statutes_file, 'r') as f:
            for line in f:
                if max_docs and count >= max_docs:
                    break
                    
                if line.strip():
                    statute = json.loads(line)
                    
                    # Create clean content for embedding
                    content = self._clean_statute_text(statute.get('text', ''))
                    
                    doc = UnifiedDocument(
                        doc_id=f"statute_{statute.get('section_code', 'unknown')}",
                        doc_type="statute",
                        title=f"§ {statute.get('section_code', 'unknown')} - {statute.get('section_name', 'Untitled')}",
                        content=content,
                        metadata={
                            'section_code': statute.get('section_code'),
                            'chapter_num': statute.get('chapter_num'),
                            'chapter_name': statute.get('chapter_name'),
                            'citation': statute.get('citation'),
                            'source_url': statute.get('source_url'),
                            'title_roman': statute.get('title_roman'),
                            'title_name': statute.get('title_name')
                        }
                    )
                    
                    self.documents.append(doc)
                    count += 1
        
        console.print(f"[green]Loaded {count} statutes[/green]")
    
    def load_court_opinions(self, opinions_dir: Path, max_docs: Optional[int] = None):
        """Load court opinions from JSON files."""
        console.print(f"[blue]Loading court opinions from {opinions_dir}[/blue]")
        
        if not opinions_dir.exists():
            console.print(f"[yellow]Warning: {opinions_dir} not found[/yellow]")
            return
        
        count = 0
        opinion_files = list(opinions_dir.glob("*.json"))
        
        for file_path in opinion_files:
            if max_docs and count >= max_docs:
                break
                
            try:
                with open(file_path, 'r') as f:
                    opinion = json.load(f)
                
                # Extract content
                content = opinion.get('content', '') or opinion.get('text', '')
                title = opinion.get('title', '') or opinion.get('case_name', 'Untitled Opinion')
                
                doc = UnifiedDocument(
                    doc_id=f"opinion_{file_path.stem}",
                    doc_type="court_opinion",
                    title=title,
                    content=content,
                    metadata={
                        'court': opinion.get('court', ''),
                        'date': opinion.get('date', ''),
                        'case_number': opinion.get('case_number', ''),
                        'judges': opinion.get('judges', []),
                        'disposition': opinion.get('disposition', ''),
                        'source_url': opinion.get('source_url', '')
                    }
                )
                
                self.documents.append(doc)
                count += 1
                
            except Exception as e:
                console.print(f"[red]Error loading {file_path}: {e}[/red]")
                continue
        
        console.print(f"[green]Loaded {count} court opinions[/green]")
    
    def load_jury_instructions(self, instructions_file: Path):
        """Load jury instructions from JSON file."""
        console.print(f"[blue]Loading jury instructions from {instructions_file}[/blue]")
        
        if not instructions_file.exists():
            console.print(f"[yellow]Warning: {instructions_file} not found[/yellow]")
            return
        
        with open(instructions_file, 'r') as f:
            instructions = json.load(f)
        
        count = 0
        for instruction in instructions:
            doc = UnifiedDocument(
                doc_id=f"jury_{instruction['instruction_id']}",
                doc_type="jury_instruction",
                title=f"Instruction {instruction['instruction_id']}: {instruction['title']}",
                content=instruction['full_text'],
                metadata={
                    'instruction_id': instruction['instruction_id'],
                    'chapter': instruction.get('chapter'),
                    'chapter_title': instruction.get('chapter_title'),
                    'statutes_referenced': instruction.get('statutes_referenced', []),
                    'elements': instruction.get('elements', []),
                    'jury_text': instruction.get('jury_text', []),
                    'judge_directions': instruction.get('judge_directions', []),
                    'variables': instruction.get('variables', []),
                    'source_url': instruction['source_url']
                }
            )
            
            self.documents.append(doc)
            count += 1
        
        console.print(f"[green]Loaded {count} jury instructions[/green]")
    
    def _clean_statute_text(self, text: str) -> str:
        """Clean statute text for better embedding."""
        # Remove duplicate lines and excessive whitespace
        lines = [line.strip() for line in text.split('\n') if line.strip()]
        seen_lines = set()
        clean_lines = []
        
        for line in lines:
            if line not in seen_lines:
                clean_lines.append(line)
                seen_lines.add(line)
        
        return '\n'.join(clean_lines)
    
    def build_embeddings(self, output_dir: Path, shard_size: int = 1000):
        """Build embeddings in shards for memory efficiency."""
        if not self.model:
            self.load_model()
        
        output_dir.mkdir(parents=True, exist_ok=True)
        shards_dir = output_dir / "shards"
        shards_dir.mkdir(exist_ok=True)
        
        total_docs = len(self.documents)
        num_shards = math.ceil(total_docs / shard_size)
        
        console.print(f"[blue]Building embeddings for {total_docs} documents in {num_shards} shards[/blue]")
        
        all_embeddings = []
        document_metadata = []
        
        for shard_idx in range(num_shards):
            start_idx = shard_idx * shard_size
            end_idx = min(start_idx + shard_size, total_docs)
            shard_docs = self.documents[start_idx:end_idx]
            
            console.print(f"[blue]Processing shard {shard_idx + 1}/{num_shards} ({len(shard_docs)} documents)[/blue]")
            
            # Generate embeddings for this shard
            texts = [doc.content for doc in shard_docs]
            shard_embeddings = self.model.encode(
                texts, 
                batch_size=self.batch_size,
                show_progress_bar=True,
                convert_to_numpy=True,
                normalize_embeddings=True
            )
            
            # Save shard
            shard_file = shards_dir / f"shard_{shard_idx:05d}.npz"
            np.savez_compressed(shard_file, embeddings=shard_embeddings)
            
            # Save document metadata for this shard
            shard_metadata = [doc.to_dict() for doc in shard_docs]
            metadata_file = shards_dir / f"shard_{shard_idx:05d}.jsonl"
            with open(metadata_file, 'w') as f:
                for doc_data in shard_metadata:
                    f.write(json.dumps(doc_data) + '\n')
            
            all_embeddings.append(shard_embeddings)
            document_metadata.extend(shard_metadata)
        
        # Combine all embeddings
        console.print("[blue]Combining embeddings into final index[/blue]")
        combined_embeddings = np.vstack(all_embeddings)
        
        # Build FAISS index
        dimension = combined_embeddings.shape[1]
        index = faiss.IndexFlatIP(dimension)  # Inner product for normalized vectors
        index.add(combined_embeddings.astype('float32'))
        
        # Save index
        index_file = output_dir / "index.faiss"
        faiss.write_index(index, str(index_file))
        
        # Save document metadata
        documents_file = output_dir / "documents.jsonl"
        with open(documents_file, 'w') as f:
            for doc_data in document_metadata:
                f.write(json.dumps(doc_data) + '\n')
        
        # Save document IDs
        ids_file = output_dir / "ids.jsonl"
        with open(ids_file, 'w') as f:
            for doc_data in document_metadata:
                f.write(doc_data['doc_id'] + '\n')
        
        # Save metadata
        meta = {
            "model_name": self.model_name,
            "dimension": dimension,
            "normalize": True,
            "index_type": "IndexFlatIP",
            "created_at": datetime.now(timezone.utc).isoformat(),
            "num_vectors": len(combined_embeddings),
            "version": "2.0",
            "document_types": {
                "statute": sum(1 for doc in self.documents if doc.doc_type == "statute"),
                "court_opinion": sum(1 for doc in self.documents if doc.doc_type == "court_opinion"), 
                "jury_instruction": sum(1 for doc in self.documents if doc.doc_type == "jury_instruction")
            }
        }
        
        meta_file = output_dir / "meta.json"
        with open(meta_file, 'w') as f:
            json.dump(meta, f, indent=2)
        
        console.print(f"[green]✓ Built unified index with {len(combined_embeddings)} documents[/green]")
        console.print(f"[green]  - Statutes: {meta['document_types']['statute']}[/green]")
        console.print(f"[green]  - Court Opinions: {meta['document_types']['court_opinion']}[/green]")
        console.print(f"[green]  - Jury Instructions: {meta['document_types']['jury_instruction']}[/green]")
        console.print(f"[green]  - Index saved to: {index_file}[/green]")
        
        return index, document_metadata


def main():
    """Main execution function."""
    import argparse
    
    parser = argparse.ArgumentParser(description='Build unified legal authorities index')
    parser.add_argument('--statutes', type=Path, 
                       default='data/jsonl/fl_statutes_sections.jsonl',
                       help='Path to statutes JSONL file')
    parser.add_argument('--opinions', type=Path,
                       default='data/opinions/json',
                       help='Directory containing court opinion JSON files')
    parser.add_argument('--instructions', type=Path,
                       default='data/jury_instructions/criminal_instructions.json',
                       help='Path to jury instructions JSON file')
    parser.add_argument('--output', type=Path,
                       default='data/unified_index',
                       help='Output directory for unified index')
    parser.add_argument('--model', default='sentence-transformers/all-MiniLM-L6-v2',
                       help='Embedding model to use')
    parser.add_argument('--max-statutes', type=int,
                       help='Maximum number of statutes to process')
    parser.add_argument('--max-opinions', type=int, 
                       help='Maximum number of opinions to process')
    parser.add_argument('--shard-size', type=int, default=1000,
                       help='Number of documents per shard')
    
    args = parser.parse_args()
    
    # Build the unified index
    builder = UnifiedIndexBuilder(model_name=args.model)
    
    # Load all document types
    builder.load_statutes(args.statutes, max_docs=args.max_statutes)
    builder.load_court_opinions(args.opinions, max_docs=args.max_opinions)
    builder.load_jury_instructions(args.instructions)
    
    if not builder.documents:
        console.print("[red]No documents loaded! Check file paths.[/red]")
        return
    
    # Build embeddings and index
    builder.build_embeddings(args.output, shard_size=args.shard_size)
    
    console.print(f"[green]Unified index build complete! Total documents: {len(builder.documents)}[/green]")


if __name__ == "__main__":
    main()