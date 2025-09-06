#!/usr/bin/env python3
"""
Generate fielded chunks from parsed opinions and rules.
"""

import json
from pathlib import Path
from typing import Dict, List, Iterator
from datetime import datetime

def chunk_opinion(opinion: Dict) -> Iterator[Dict]:
    """Generate fielded chunks from a parsed opinion."""
    base_id = f"opinion_{Path(opinion['file_path']).stem}"
    
    # Metadata to include with each chunk
    base_metadata = {
        'source_type': 'opinion',
        'file_path': opinion['file_path'],
        'opinion_date': opinion['metadata'].get('opinion_date'),
        'court': opinion['metadata'].get('court'),
        'case_number': opinion['metadata'].get('case_number'),
        'reporter_cite': opinion['metadata'].get('reporter_cite'),
        'caption': opinion['metadata'].get('caption'),
        'statutes_cited': opinion['citations']['statutes'],
        'rules_cited': opinion['citations']['rules']
    }
    
    # Generate chunks for each field type
    field_types = ['rule_blocks', 'standard_blocks', 'holding_blocks', 'analysis_blocks']
    
    for field in field_types:
        blocks = opinion['blocks'].get(field, [])
        for i, block in enumerate(blocks):
            if len(block.strip()) < 100:  # Skip very short blocks
                continue
                
            chunk_id = f"{base_id}::{field}::{i}"
            
            yield {
                'id': chunk_id,
                'text': block.strip(),
                'field_type': field.replace('_blocks', ''),
                'field_index': i,
                'metadata': base_metadata
            }
    
    # Also create a main chunk with full text (for comprehensive search)
    if opinion['text']:
        # Truncate very long opinions for the main chunk
        text = opinion['text'][:4000] + "..." if len(opinion['text']) > 4000 else opinion['text']
        
        yield {
            'id': f"{base_id}::full::0",
            'text': text,
            'field_type': 'full',
            'field_index': 0,
            'metadata': base_metadata
        }

def chunk_rule(rule: Dict) -> Iterator[Dict]:
    """Generate fielded chunks from a parsed rule."""
    base_id = f"rule_{rule['rule_number'].replace('.', '_')}"
    
    base_metadata = {
        'source_type': 'rule',
        'rule_number': rule['rule_number'],
        'rule_title': rule['rule_title'],
        'is_key_rule': rule.get('is_key_rule', False),
        'rule_base': rule.get('rule_base', '')
    }
    
    # Main rule chunk
    yield {
        'id': f"{base_id}::rule::0",
        'text': rule['rule_text'],
        'field_type': 'rule',
        'field_index': 0,
        'metadata': base_metadata
    }
    
    # Subsection chunks
    structure = rule.get('structure', {})
    
    for i, subsection in enumerate(structure.get('subsections', [])):
        if len(subsection['text'].strip()) < 50:
            continue
            
        yield {
            'id': f"{base_id}::subsection::{i}",
            'text': subsection['text'],
            'field_type': 'subsection',
            'field_index': i,
            'subsection_marker': subsection['marker'],
            'metadata': base_metadata
        }
    
    # Subdivision chunks
    for i, subdivision in enumerate(structure.get('subdivisions', [])):
        if len(subdivision['text'].strip()) < 50:
            continue
            
        yield {
            'id': f"{base_id}::subdivision::{i}",
            'text': subdivision['text'],
            'field_type': 'subdivision', 
            'field_index': i,
            'subdivision_marker': subdivision['marker'],
            'metadata': base_metadata
        }

def create_all_chunks() -> List[Dict]:
    """Create chunks from all parsed opinions and rules."""
    JSON_DIR = Path("data/opinions/json")
    CHUNKS_DIR = Path("data/opinions/chunks")
    CHUNKS_DIR.mkdir(parents=True, exist_ok=True)
    
    all_chunks = []
    
    # Process parsed opinions
    print("Processing opinions...")
    opinion_count = 0
    for json_path in JSON_DIR.glob("*_parsed.json"):
        try:
            opinion = json.loads(json_path.read_text())
            
            chunks = list(chunk_opinion(opinion))
            all_chunks.extend(chunks)
            opinion_count += 1
            
            if opinion_count % 10 == 0:
                print(f"  Processed {opinion_count} opinions, {len(all_chunks)} chunks so far")
                
        except Exception as e:
            print(f"Error processing {json_path}: {e}")
    
    print(f"Processed {opinion_count} opinions")
    
    # Process rules
    rules_path = JSON_DIR / "fl_crim_proc_rules.json"
    if rules_path.exists():
        print("Processing criminal procedure rules...")
        try:
            rules = json.loads(rules_path.read_text())
            
            for rule in rules:
                chunks = list(chunk_rule(rule))
                all_chunks.extend(chunks)
                
            print(f"Processed {len(rules)} rules")
        except Exception as e:
            print(f"Error processing rules: {e}")
    
    # Save all chunks
    chunks_path = CHUNKS_DIR / "all_chunks.jsonl"
    with open(chunks_path, 'w') as f:
        for chunk in all_chunks:
            f.write(json.dumps(chunk) + '\n')
    
    print(f"Saved {len(all_chunks)} total chunks to {chunks_path}")
    
    # Generate statistics
    stats = generate_chunk_stats(all_chunks)
    stats_path = CHUNKS_DIR / "chunk_stats.json"
    stats_path.write_text(json.dumps(stats, indent=2))
    
    return all_chunks

def generate_chunk_stats(chunks: List[Dict]) -> Dict:
    """Generate statistics about the chunks."""
    stats = {
        'total_chunks': len(chunks),
        'timestamp': datetime.now().isoformat(),
        'field_distribution': {},
        'source_distribution': {},
        'avg_chunk_length': 0,
        'court_distribution': {},
        'rule_distribution': {}
    }
    
    total_length = 0
    
    for chunk in chunks:
        # Field type distribution
        field_type = chunk.get('field_type', 'unknown')
        stats['field_distribution'][field_type] = stats['field_distribution'].get(field_type, 0) + 1
        
        # Source type distribution
        source_type = chunk['metadata'].get('source_type', 'unknown')
        stats['source_distribution'][source_type] = stats['source_distribution'].get(source_type, 0) + 1
        
        # Text length
        total_length += len(chunk['text'])
        
        # Court distribution (for opinions)
        if source_type == 'opinion':
            court = chunk['metadata'].get('court', 'unknown')
            stats['court_distribution'][court] = stats['court_distribution'].get(court, 0) + 1
        
        # Rule distribution
        if source_type == 'rule':
            rule_base = chunk['metadata'].get('rule_base', 'unknown')
            stats['rule_distribution'][rule_base] = stats['rule_distribution'].get(rule_base, 0) + 1
    
    stats['avg_chunk_length'] = total_length / len(chunks) if chunks else 0
    
    return stats

def main():
    """Create all chunks and generate statistics."""
    chunks = create_all_chunks()
    
    # Print summary
    stats_path = Path("data/opinions/chunks/chunk_stats.json")
    if stats_path.exists():
        stats = json.loads(stats_path.read_text())
        
        print("\nChunking Statistics:")
        print(f"  Total chunks: {stats['total_chunks']}")
        print(f"  Average length: {stats['avg_chunk_length']:.0f} chars")
        
        print("\n  Field distribution:")
        for field, count in sorted(stats['field_distribution'].items()):
            print(f"    {field}: {count}")
        
        print("\n  Source distribution:")
        for source, count in sorted(stats['source_distribution'].items()):
            print(f"    {source}: {count}")
        
        if stats['court_distribution']:
            print("\n  Court distribution:")
            for court, count in sorted(stats['court_distribution'].items()):
                if court != 'unknown':
                    print(f"    {court}: {count}")

if __name__ == "__main__":
    main()