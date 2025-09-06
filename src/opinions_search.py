#!/usr/bin/env python3
"""
Search opinions FAISS index with lazy loading.
"""

import json
from pathlib import Path
from typing import List, Dict, Optional, Tuple

import faiss
import numpy as np
from sentence_transformers import SentenceTransformer

# Global lazy-loaded components
_model = None
_index = None 
_chunks = None
_metadata = None

def _load_index() -> Tuple[SentenceTransformer, faiss.Index, List[Dict], Dict]:
    """Lazy load the opinions index, model, and metadata."""
    global _model, _index, _chunks, _metadata
    
    if _index is not None:
        return _model, _index, _chunks, _metadata
    
    index_dir = Path("data/opinions/faiss")
    
    # Load metadata
    meta_path = index_dir / "meta.json"
    if not meta_path.exists():
        raise FileNotFoundError(f"No opinions index found at {index_dir}")
    
    _metadata = json.loads(meta_path.read_text())
    
    # Load model
    model_name = _metadata["model"]
    _model = SentenceTransformer(model_name)
    
    # Load FAISS index
    index_path = index_dir / "index.faiss"
    _index = faiss.read_index(str(index_path))
    
    # Load chunks from all_chunks.jsonl (the actual source data)
    chunks_path = Path("data/opinions/chunks/all_chunks.jsonl")
    _chunks = []
    
    if chunks_path.exists():
        with open(chunks_path) as f:
            for line in f:
                if line.strip():
                    _chunks.append(json.loads(line))
    else:
        # Fallback: create minimal chunks from IDs
        ids_path = index_dir / "ids.jsonl"
        with open(ids_path) as f:
            for line in f:
                chunk_id = line.strip()
                _chunks.append({
                    'id': chunk_id,
                    'text': f"[Content from {chunk_id}]",
                    'field_type': 'unknown',
                    'metadata': {}
                })
    
    print(f"Loaded opinions index: {len(_chunks)} chunks, model={model_name}")
    return _model, _index, _chunks, _metadata

def search_opinions(query: str, k: int = 10) -> List[Dict]:
    """
    Search opinions index and return results with metadata.
    
    Returns list of results with:
    - id: chunk ID
    - text: chunk text  
    - score: similarity score
    - field_type: type of legal field (rule, holding, analysis, etc.)
    - source_url: URL to the original opinion (if available)
    - citation: formatted citation
    """
    try:
        model, index, chunks, metadata = _load_index()
    except Exception as e:
        print(f"Error loading opinions index: {e}")
        return []
    
    # Prepare query with E5 prefix
    query_text = f"query: {query}"
    
    # Generate query embedding
    query_embedding = model.encode(
        [query_text],
        normalize_embeddings=True,
        show_progress_bar=False,
        convert_to_numpy=True
    )
    
    # Search index
    scores, indices = index.search(query_embedding.astype(np.float32), k)
    
    # Load provenance map for source URLs
    provenance_map = {}
    idx_path = Path("data/opinions/raw/index.jsonl")
    if idx_path.exists():
        for line in idx_path.read_text().splitlines():
            try:
                rec = json.loads(line)
                provenance_map[rec["hash"]] = {
                    "source_url": rec.get("url", ""),
                    "source_title": rec.get("title", "")
                }
            except Exception:
                pass
    
    # Format results
    results = []
    for score, idx in zip(scores[0], indices[0]):
        if idx >= 0 and idx < len(chunks):
            chunk = chunks[idx]
            meta = chunk.get('metadata', {})
            
            # Extract hash from file path to get source URL
            file_path = meta.get('file_path', '')
            file_hash = Path(file_path).stem if file_path else ''
            prov = provenance_map.get(file_hash, {})
            
            # Format result
            result = {
                'id': chunk['id'],
                'text': chunk['text'][:500] + "..." if len(chunk['text']) > 500 else chunk['text'],
                'score': float(score),
                'field_type': chunk.get('field_type', 'unknown'),
                'source_url': prov.get('source_url', ''),
            }
            
            # Add formatted citation for display
            if meta.get('source_type') == 'opinion':
                court = meta.get('court', 'Unknown Court')
                date = meta.get('opinion_date', '')[:10] if meta.get('opinion_date') else 'Unknown Date'
                caption = meta.get('caption', 'Unknown Case')
                cite = meta.get('reporter_cite', '')
                
                citation = f"{court}"
                if date:
                    citation += f" ({date})"
                if caption:
                    citation += f" - {caption}"
                if cite:
                    citation += f" [{cite}]"
                    
                result['citation'] = citation
                
            elif meta.get('source_type') == 'rule':
                rule_num = meta.get('rule_number', 'Unknown')
                rule_title = meta.get('rule_title', '')
                result['citation'] = f"Fla. R. Crim. P. {rule_num}: {rule_title}"
            else:
                # Fallback citation
                result['citation'] = prov.get('source_title', 'Opinion')
            
            results.append(result)
    
    return results

def get_stats() -> Dict:
    """Get statistics about the opinions index."""
    try:
        model, index, chunks, metadata = _load_index()
        
        field_counts = {}
        source_counts = {}
        
        for chunk in chunks:
            field_type = chunk.get('field_type', 'unknown')
            field_counts[field_type] = field_counts.get(field_type, 0) + 1
            
            source_type = chunk.get('metadata', {}).get('source_type', 'unknown')
            source_counts[source_type] = source_counts.get(source_type, 0) + 1
        
        return {
            'total_chunks': len(chunks),
            'index_size': index.ntotal,
            'model': metadata['model'],
            'created_at': metadata.get('created_at'),
            'field_distribution': field_counts,
            'source_distribution': source_counts
        }
        
    except Exception as e:
        return {'error': str(e)}

def main():
    """Test opinions search."""
    import argparse
    
    parser = argparse.ArgumentParser()
    parser.add_argument("query", help="Search query")
    parser.add_argument("--k", type=int, default=5, help="Number of results")
    parser.add_argument("--stats", action="store_true", help="Show index stats")
    args = parser.parse_args()
    
    if args.stats:
        stats = get_stats()
        print("\nOpinions Index Statistics:")
        for key, value in stats.items():
            print(f"  {key}: {value}")
        print()
    
    print(f"Searching for: '{args.query}'")
    results = search_opinions(args.query, args.k)
    
    if not results:
        print("No results found.")
        return
    
    print(f"\nFound {len(results)} results:")
    for i, result in enumerate(results, 1):
        print(f"\n{i}. [Score: {result['score']:.3f}] [{result['field_type']}]")
        if 'citation' in result:
            print(f"   {result['citation']}")
        print(f"   {result['text']}")

if __name__ == "__main__":
    main()