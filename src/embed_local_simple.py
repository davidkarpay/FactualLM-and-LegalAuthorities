#!/usr/bin/env python3
"""
Simple embedding script for local PDFs.
"""

import json
import numpy as np
import faiss
from pathlib import Path
from sentence_transformers import SentenceTransformer

def main():
    """Embed chunks and create FAISS index."""
    
    # Load chunks
    chunks_path = Path("data/opinions/chunks/all_chunks.jsonl")
    chunks = []
    with open(chunks_path) as f:
        for line in f:
            if line.strip():
                chunks.append(json.loads(line))
    
    print(f"Loading {len(chunks)} chunks...")
    
    if not chunks:
        print("No chunks to embed!")
        return
    
    # Prepare texts with e5 prefix
    texts = [f"passage: {c['text']}" for c in chunks]
    ids = [c['id'] for c in chunks]
    
    # Load model
    print("Loading embedding model...")
    model = SentenceTransformer("intfloat/e5-small-v2", device="cpu")
    model.max_seq_length = 256
    
    # Embed in small batches
    print("Generating embeddings...")
    all_vecs = []
    batch_size = 4
    
    for i in range(0, len(texts), batch_size):
        batch = texts[i:i+batch_size]
        print(f"  Batch {i//batch_size + 1}/{(len(texts)-1)//batch_size + 1}")
        vecs = model.encode(
            batch,
            batch_size=batch_size,
            convert_to_numpy=True,
            normalize_embeddings=True,
            show_progress_bar=False
        )
        all_vecs.append(vecs)
    
    # Combine vectors
    embeddings = np.vstack(all_vecs).astype("float32")
    print(f"Generated {embeddings.shape[0]} embeddings of dim {embeddings.shape[1]}")
    
    # Create FAISS index
    dim = embeddings.shape[1]
    index = faiss.IndexFlatIP(dim)
    index.add(embeddings)
    
    # Save
    out_dir = Path("data/opinions/faiss")
    out_dir.mkdir(parents=True, exist_ok=True)
    
    faiss.write_index(index, str(out_dir / "index.faiss"))
    (out_dir / "ids.jsonl").write_text("\n".join(ids))
    
    # Update metadata
    meta = {
        "model": "intfloat/e5-small-v2",
        "dim": int(dim),
        "count": index.ntotal,
        "normalize": True,
        "source": "local_pdfs"
    }
    (out_dir / "meta.json").write_text(json.dumps(meta, indent=2))
    
    print(f"\nFAISS index created: {index.ntotal} vectors")
    print(f"Saved to: {out_dir}")

if __name__ == "__main__":
    main()