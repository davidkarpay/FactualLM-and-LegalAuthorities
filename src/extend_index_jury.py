#!/usr/bin/env python3
"""
Extend existing FAISS index to include jury instructions.
"""

import json
import numpy as np
from pathlib import Path
from typing import List, Dict, Any
from sentence_transformers import SentenceTransformer
from rich.console import Console

console = Console()


class JuryInstructionIndexer:
    """Adds jury instructions to existing search index."""
    
    def __init__(self, index_dir: Path, instructions_file: Path):
        self.index_dir = index_dir
        self.instructions_file = instructions_file
        self.model = None
        
    def load_model(self):
        """Load the same embedding model used for statutes."""
        # Use same model as existing index
        meta_file = self.index_dir / "meta.json"
        if meta_file.exists():
            meta = json.loads(meta_file.read_text())
            model_name = meta.get('model', 'intfloat/e5-small-v2')
        else:
            model_name = 'intfloat/e5-small-v2'
            
        console.print(f"[blue]Loading model: {model_name}[/blue]")
        self.model = SentenceTransformer(model_name)
        console.print("[green]Model loaded[/green]")
        
    def process_jury_instructions(self) -> List[Dict[str, Any]]:
        """Process jury instructions into search-compatible format."""
        console.print(f"[blue]Loading jury instructions from {self.instructions_file}[/blue]")
        
        if not self.instructions_file.exists():
            console.print(f"[red]File not found: {self.instructions_file}[/red]")
            return []
            
        with open(self.instructions_file, 'r') as f:
            instructions = json.load(f)
        
        processed_docs = []
        
        for instruction in instructions:
            # Create document compatible with search system
            doc_id = f"jury_{instruction['instruction_id']}"
            
            doc = {
                "id": doc_id,
                "doc_type": "jury_instruction",
                "title_roman": "",  # Not applicable for instructions
                "chapter_num": instruction.get('chapter', 0),
                "section_code": instruction['instruction_id'],
                "section_name": instruction['title'],
                "label_path": f"Instruction {instruction['instruction_id']}",
                "text": instruction['full_text'],
                "citation": f"Fla. Std. Criminal Jury Instr. {instruction['instruction_id']}",
                "source_url": instruction['source_url'],
                "title_name": instruction.get('chapter_title', ''),
                "chapter_name": instruction.get('chapter_title', f"Chapter {instruction.get('chapter', 0)}"),
                
                # Jury instruction specific metadata
                "instruction_id": instruction['instruction_id'],
                "statutes_referenced": instruction.get('statutes_referenced', []),
                "elements": instruction.get('elements', []),
                "jury_text": instruction.get('jury_text', []),
                "judge_directions": instruction.get('judge_directions', []),
                "variables": instruction.get('variables', [])
            }
            
            processed_docs.append(doc)
        
        console.print(f"[green]Processed {len(processed_docs)} jury instructions[/green]")
        return processed_docs
    
    def create_embeddings(self, documents: List[Dict[str, Any]]) -> np.ndarray:
        """Create embeddings for jury instruction documents."""
        if not self.model:
            self.load_model()
            
        console.print("[blue]Creating embeddings for jury instructions[/blue]")
        
        # Extract text content for embedding
        texts = []
        for doc in documents:
            # Combine title and content for better search
            combined_text = f"{doc['section_name']} {doc['text']}"
            texts.append(combined_text)
        
        # Generate embeddings
        embeddings = self.model.encode(
            texts,
            batch_size=32,
            show_progress_bar=True,
            convert_to_numpy=True,
            normalize_embeddings=True
        )
        
        console.print(f"[green]Created embeddings: {embeddings.shape}[/green]")
        return embeddings
    
    def save_extended_metadata(self, documents: List[Dict[str, Any]], output_dir: Path):
        """Save jury instruction metadata to be compatible with search system."""
        output_dir.mkdir(parents=True, exist_ok=True)
        
        # Save documents in JSONL format
        docs_file = output_dir / "jury_documents.jsonl"
        with open(docs_file, 'w') as f:
            for doc in documents:
                f.write(json.dumps(doc) + '\n')
        
        # Save document IDs
        ids_file = output_dir / "jury_ids.jsonl"
        with open(ids_file, 'w') as f:
            for doc in documents:
                f.write(doc['id'] + '\n')
        
        console.print(f"[green]Saved metadata for {len(documents)} jury instructions[/green]")
        
    def create_standalone_index(self, output_dir: Path):
        """Create a standalone searchable index for jury instructions."""
        output_dir.mkdir(parents=True, exist_ok=True)
        
        # Process instructions
        documents = self.process_jury_instructions()
        if not documents:
            return
            
        # Create embeddings  
        embeddings = self.create_embeddings(documents)
        
        # Save embeddings as NPZ (since we don't have FAISS available)
        embeddings_file = output_dir / "embeddings.npz"
        np.savez_compressed(embeddings_file, embeddings=embeddings)
        
        # Save metadata
        self.save_extended_metadata(documents, output_dir)
        
        # Save metadata file
        meta = {
            "model": self.model.model_name if hasattr(self.model, 'model_name') else 'intfloat/e5-small-v2',
            "dimension": embeddings.shape[1],
            "num_documents": len(documents),
            "document_type": "jury_instructions",
            "created_at": json.loads(json.dumps({"time": "now"}))["time"]  # Simple timestamp placeholder
        }
        
        meta_file = output_dir / "meta.json"
        with open(meta_file, 'w') as f:
            json.dump(meta, f, indent=2)
        
        console.print(f"[green]Created jury instructions index with {len(documents)} documents[/green]")
        console.print(f"[green]Saved to: {output_dir}[/green]")


def main():
    """Main execution function."""
    import argparse
    
    parser = argparse.ArgumentParser(description='Extend index with jury instructions')
    parser.add_argument('--index-dir', type=Path,
                       default='data/faiss',
                       help='Existing FAISS index directory')
    parser.add_argument('--instructions', type=Path,
                       default='data/jury_instructions/criminal_instructions.json',
                       help='Jury instructions JSON file')
    parser.add_argument('--output', type=Path,
                       default='data/jury_index',
                       help='Output directory for jury instruction index')
    
    args = parser.parse_args()
    
    # Create the indexer and process
    indexer = JuryInstructionIndexer(args.index_dir, args.instructions)
    indexer.create_standalone_index(args.output)
    
    console.print("[green]Jury instruction indexing complete![/green]")


if __name__ == "__main__":
    main()