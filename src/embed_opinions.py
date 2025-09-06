#!/usr/bin/env python3
"""
Sharded/resumable embeddings for opinions (embed → finalize).
"""
from __future__ import annotations

import json
import math
import time
import argparse
import numpy as np
import faiss
from pathlib import Path
from typing import List, Dict
from sentence_transformers import SentenceTransformer
import os

# Set environment variables to prevent tokenizer parallelism deadlocks
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")

def load_nodes(path: Path) -> List[Dict]:
    """Load chunks from JSONL file."""
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]

def write_shard(out_dir: Path, shard_idx: int, ids: List[str], vecs: np.ndarray):
    """Write a shard of embeddings to disk."""
    out_dir.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(out_dir / f"shard_{shard_idx:05d}.npz", embeddings=vecs.astype("float32"))
    (out_dir / f"shard_{shard_idx:05d}.ids").write_text("\n".join(ids))

def shard_done(out_dir: Path, shard_idx: int) -> bool:
    """Check if a shard has already been processed."""
    return (out_dir / f"shard_{shard_idx:05d}.npz").exists() and (out_dir / f"shard_{shard_idx:05d}.ids").exists()

def iter_shards(items: List[Dict], shard_size: int):
    """Iterate over items in shard-sized chunks."""
    n = len(items)
    k = math.ceil(n / max(1, shard_size))
    for i in range(k):
        s = i * shard_size
        e = min((i + 1) * shard_size, n)
        yield i, items[s:e]

def embed_cmd(inp: str, out: str, model_name: str, device: str, batch: int, max_seq_len: int, shard_size: int, resume: bool):
    """Embed chunks into shards."""
    inp_path = Path(inp)
    out_dir = Path(out)
    out_dir.mkdir(parents=True, exist_ok=True)
    shards_dir = out_dir / "shards"
    shards_dir.mkdir(parents=True, exist_ok=True)
    
    # Load nodes/chunks
    if inp_path.suffix == ".jsonl":
        nodes = load_nodes(inp_path)
    else:
        # Try loading from chunks directory
        chunks_path = Path("data/opinions/chunks/all_chunks.jsonl")
        if chunks_path.exists():
            nodes = []
            with open(chunks_path) as f:
                for line in f:
                    if line.strip():
                        nodes.append(json.loads(line))
        else:
            raise ValueError(f"No chunks found at {inp_path} or {chunks_path}")
    
    # Build texts/ids upfront (passage prefix for e5)
    docs = []
    for n in nodes:
        if n.get("text", "").strip():
            docs.append({
                "id": n.get("id", n.get("doc_id", "")),
                "text": f"passage: {n['text']}"
            })
    
    if not docs:
        print("No documents to embed!")
        return
    
    # Load model
    print(f"Loading {model_name} on {device}")
    model = SentenceTransformer(model_name, device=device)
    try:
        model.max_seq_length = max_seq_len
    except:
        pass
    
    dim = None
    total = 0
    
    # Process shards
    for idx, chunk in iter_shards(docs, shard_size):
        if resume and shard_done(shards_dir, idx):
            print(f"Shard {idx} already exists, skipping...")
            total += len(chunk)
            continue
        
        ids = [d["id"] for d in chunk]
        texts = [d["text"] for d in chunk]
        
        print(f"Processing shard {idx} ({len(texts)} documents)...")
        vecs = model.encode(
            texts,
            batch_size=batch,
            convert_to_numpy=True,
            normalize_embeddings=True,
            show_progress_bar=False   # keeps stdout clean & avoids some TTY stalls
        )
        
        dim = vecs.shape[1]
        write_shard(shards_dir, idx, ids, vecs)
        total += len(chunk)
        print(f"Shard {idx} complete ({total}/{len(docs)} total)")
    
    # Save metadata
    meta = {
        "model": model_name,
        "dim": int(dim or 384),
        "normalize": True,
        "device": device,
        "max_seq_len": max_seq_len,
        "shards": idx+1 if total else 0
    }
    (out_dir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2))
    print(f"Embedded {total} docs into shards at {shards_dir}")

def finalize_cmd(out: str):
    """Combine shards into final FAISS index."""
    out_dir = Path(out)
    shards_dir = out_dir / "shards"
    
    if not shards_dir.exists():
        print(f"No shards directory found at {shards_dir}")
        return
    
    # Load metadata
    meta = json.loads((out_dir / "meta.json").read_text())
    dim = meta["dim"]
    
    # Create FAISS index
    index = faiss.IndexFlatIP(dim)
    ids_all = []
    
    # Load all shards in order
    for npz in sorted(shards_dir.glob("shard_*.npz")):
        arr = np.load(npz)["embeddings"].astype("float32")
        index.add(arr)
        ids_all += (npz.with_suffix(".ids").read_text().splitlines())
    
    # Save final index
    faiss.write_index(index, str(out_dir / "index.faiss"))
    (out_dir / "ids.jsonl").write_text("\n".join(ids_all))
    
    # Update metadata
    meta["count"] = index.ntotal
    meta["created_at"] = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())
    meta["source"] = "opinions"
    meta["version"] = "1.0"
    (out_dir / "meta.json").write_text(json.dumps(meta, indent=2))
    
    print(f"Final FAISS index: {index.ntotal} vectors (dim={dim})")
    print(f"Index saved to {out_dir / 'index.faiss'}")

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    
    # Embed subcommand
    e = sub.add_parser("embed", help="Embed chunks into shards")
    e.add_argument("--in", dest="inp", default="data/opinions/chunks/all_chunks.jsonl")
    e.add_argument("--out", dest="out", default="data/opinions/faiss")
    e.add_argument("--model", default="intfloat/e5-small-v2")
    e.add_argument("--device", default="cpu", choices=["cpu", "cuda", "mps"])
    e.add_argument("--batch", type=int, default=128)
    e.add_argument("--max-seq-len", type=int, default=256)
    e.add_argument("--shard-size", type=int, default=5000)
    e.add_argument("--resume", action="store_true", help="Resume from existing shards")
    
    # Finalize subcommand
    f = sub.add_parser("finalize", help="Combine shards into final index")
    f.add_argument("--out", dest="out", default="data/opinions/faiss")
    
    args = ap.parse_args()
    
    if args.cmd == "embed":
        embed_cmd(
            args.inp, args.out, args.model, args.device,
            args.batch, args.max_seq_len, args.shard_size, args.resume
        )
    else:
        finalize_cmd(args.out)