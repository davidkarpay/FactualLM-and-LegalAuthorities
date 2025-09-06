#!/usr/bin/env python3
"""
Generate fielded chunks from parsed opinions and rules.
"""

import json
from pathlib import Path
from typing import Dict, List, Iterator
import orjson

DATA_DIR = Path("data/opinions")
JSON_DIR = DATA_DIR / "json"
CHUNKS_DIR = DATA_DIR / "chunks"

def chunk_opinion(opinion: Dict) -> Iterator[Dict]:
    """Generate fielded chunks from a parsed opinion."""
    base_id = opinion.get('doc_id', 'unknown')
    
    # Metadata to include with each chunk
    base_metadata = {
        'source_type': 'opinion',
        'source_path': opinion.get('source_path', ''),
        'source_url': opinion.get('source_url', ''),
        'source_title': opinion.get('source_title', ''),
        'opinion_date': opinion.get('opinion_date'),
        'reporter_cite': opinion.get('reporter_cite'),
        'statutes_cited': opinion.get('statutes_cited', []),
        'rules_cited': opinion.get('rules_cited', [])
    }
    
    # Generate chunks for each field type
    field_types = ['rule_blocks', 'standard_blocks', 'holding_blocks', 'analysis_blocks']
    
    for field in field_types:
        blocks = opinion.get(field, [])
        for i, block in enumerate(blocks):
            if len(block.strip()) < 100:  # Skip very short blocks
                continue
                
            chunk_id = f"{base_id}::{field}::{i}"
            field_name = field.replace('_blocks', '')
            
            yield {
                'id': chunk_id,
                'text': block.strip(),
                'field': field_name,
                'field_index': i,
                'metadata': base_metadata
            }
    
    # Also create a main chunk with full text (for comprehensive search)
    if opinion.get('text'):
        # Truncate very long opinions for the main chunk
        text = opinion['text'][:4000] + "..." if len(opinion['text']) > 4000 else opinion['text']
        
        yield {
            'id': f"{base_id}::main",
            'text': text,
            'field': 'main',
            'field_index': 0,
            'metadata': base_metadata
        }

def main():
    """Process all opinions and generate chunks."""
    CHUNKS_DIR.mkdir(parents=True, exist_ok=True)
    
    print("Processing opinions...")
    
    # Load opinions
    opinions = []
    for p in JSON_DIR.glob("*.json"):
        with open(p, "r") as f:
            op = json.load(f)
            # Skip website navigation pages
            if op.get("source_url") and any(nav in op["source_url"] for nav in 
                ["Most-Recent", "Opinion-Search", "How-to-Read", "Amendments", 
                 "Analysis", "JEAC", "Websites-Cited", "Court-Rules", 
                 "Advisory-Opinions", "Caseload", "Most-Recent-Written"]):
                continue
            opinions.append(op)
    
    print(f"Loaded {len(opinions)} opinions (filtered out navigation pages)")
    
    # Generate chunks
    all_chunks = []
    for opinion in opinions:
        for chunk in chunk_opinion(opinion):
            all_chunks.append(chunk)
    
    # Save all chunks
    chunks_file = CHUNKS_DIR / "all_chunks.jsonl"
    with open(chunks_file, "wb") as f:
        for chunk in all_chunks:
            f.write(orjson.dumps(chunk) + b"\n")
    
    print(f"Saved {len(all_chunks)} total chunks to {chunks_file}")
    
    # Save as nodes for embedding
    nodes_file = CHUNKS_DIR / "nodes.jsonl"
    with open(nodes_file, "wb") as f:
        for chunk in all_chunks:
            node = {
                "id": chunk["id"],
                "text": chunk["text"],
                "field": chunk.get("field", "main"),
                "metadata": chunk["metadata"]
            }
            f.write(orjson.dumps(node) + b"\n")
    
    print(f"Saved {len(all_chunks)} nodes to {nodes_file}")
    
    # Statistics
    print("\nChunking Statistics:")
    print(f"  Total chunks: {len(all_chunks)}")
    if all_chunks:
        avg_len = sum(len(c['text']) for c in all_chunks) / len(all_chunks)
        print(f"  Average length: {avg_len:.0f} chars")
    
    print("\n  Field distribution:")
    field_counts = {}
    for chunk in all_chunks:
        field = chunk.get('field', 'unknown')
        field_counts[field] = field_counts.get(field, 0) + 1
    for field, count in sorted(field_counts.items()):
        print(f"    {field}: {count}")
    
    print("\n  Source distribution:")
    source_counts = {}
    for chunk in all_chunks:
        source = chunk['metadata'].get('source_title', 'unknown')[:30]
        source_counts[source] = source_counts.get(source, 0) + 1
    for source, count in sorted(source_counts.items())[:10]:
        print(f"    {source}: {count}")

if __name__ == "__main__":
    main()