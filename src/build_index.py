"""
Sharded/Resumable FAISS index builder for Florida Statutes.

Features:
- MPS/CPU device auto-detection with optimal batch sizes
- Sharded embedding generation for timeout-proof processing
- Resumable pipeline - skip completed shards
- Two-phase: embed (generate shards) → finalize (assemble FAISS)
- Optimized for speed: shorter sequences, larger batches, MPS acceleration
"""

import json
import math
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Dict, Tuple, Any
import hashlib

import faiss
import numpy as np
import orjson
import torch
import typer
from rich.console import Console
from rich.progress import track
from sentence_transformers import SentenceTransformer

from schema import IndexMetadata

console = Console()
app = typer.Typer(help="Sharded FAISS builder (resumable/optimized)")


class IndexLoader:
    """Loads saved FAISS index for searching (compatible with search_cli.py)."""
    
    def __init__(self, index_dir: Path):
        self.index_dir = index_dir
        self.index = None
        self.model = None
        self.documents = []
    
    def load(self):
        """Load index, model, and metadata."""
        
        console.print(f"[blue]Loading index from {self.index_dir}[/blue]")
        
        # Load metadata
        meta_file = self.index_dir / "meta.json"
        if not meta_file.exists():
            raise FileNotFoundError(f"Metadata file not found: {meta_file}")
        
        meta = json.loads(meta_file.read_text())
        console.print(f"[blue]Index metadata: {meta['model']}, {meta.get('final_vector_count', meta['count'])} vectors[/blue]")
        
        # Load FAISS index
        index_file = self.index_dir / "index.faiss"
        if not index_file.exists():
            raise FileNotFoundError(f"Index file not found: {index_file}")
        
        self.index = faiss.read_index(str(index_file))
        
        # Load model
        self.model = SentenceTransformer(meta['model'])
        
        # Load document IDs and create minimal document metadata
        ids_file = self.index_dir / "ids.jsonl"
        if ids_file.exists():
            with open(ids_file, 'r') as f:
                doc_ids = [line.strip() for line in f if line.strip()]
            
            # Create minimal document entries for search compatibility
            for i, doc_id in enumerate(doc_ids):
                # Parse document ID to extract metadata
                parts = doc_id.split('_')
                if len(parts) >= 4:
                    title_roman = parts[0]
                    chapter_num = int(parts[1]) if parts[1].isdigit() else 0
                    section_code = parts[2]
                    label_part = '_'.join(parts[3:])
                    
                    self.documents.append({
                        "id": doc_id,
                        "title_roman": title_roman,
                        "chapter_num": chapter_num,
                        "section_code": section_code,
                        "label_path": label_part.replace('_', ' '),
                        "citation": f"Fla. Stat. § {section_code} (2024)",
                        "source_url": f"https://www.flsenate.gov/Laws/Statutes/2024/{section_code.replace('.', '')}",
                        "text": f"[Content from {doc_id}]",  # Placeholder - actual text not stored
                        "title_name": "UNKNOWN",
                        "chapter_name": f"Chapter {chapter_num}",
                        "section_name": "UNKNOWN"
                    })
        
        console.print(f"[green]Index loaded: {len(self.documents)} documents[/green]")
    
    def search(self, query: str, k: int = 10):
        """Search the loaded index."""
        
        if not self.index or not self.model:
            raise ValueError("Index not loaded")
        
        # Prepare query with E5 prefix
        query_text = f"query: {query}"
        
        # Generate query embedding
        query_embedding = self.model.encode(
            [query_text],
            normalize_embeddings=True,
            show_progress_bar=False,
            convert_to_numpy=True
        )
        
        # Search index
        scores, indices = self.index.search(query_embedding.astype(np.float32), k)
        
        # Return results with metadata
        results = []
        for score, idx in zip(scores[0], indices[0]):
            if idx >= 0 and idx < len(self.documents):
                results.append((float(score), self.documents[idx]))
        
        return results


def detect_device(opt: str) -> str:
    """Detect optimal device for embeddings."""
    if opt == "cpu": 
        return "cpu"
    if opt == "mps": 
        return "mps" if torch.backends.mps.is_available() else "cpu"
    # auto
    return "mps" if torch.backends.mps.is_available() else "cpu"


def model_load(name: str, device: str, max_seq_len: int) -> SentenceTransformer:
    """Load sentence transformer model with device and sequence length optimization."""
    console.print(f"[blue]Loading {name} on {device}[/blue]")
    
    model = SentenceTransformer(name, device=device)
    try:
        model.max_seq_length = max_seq_len
        console.print(f"[blue]Set max_seq_length to {max_seq_len}[/blue]")
    except Exception as e:
        console.print(f"[yellow]Could not set max_seq_length: {e}[/yellow]")
    
    return model


def normalize_rows(rows: List[Dict]) -> List[Dict]:
    """Ensure text and id exist; filter empty documents early."""
    out = []
    for r in rows:
        text = (r.get("text") or "").strip()
        if not text: 
            continue
            
        doc_id = r.get("doc_id") or f"{r.get('title_roman','')}_{r.get('chapter_num','')}_{r.get('section_code','')}_{r.get('label_path','')}"
        out.append({
            "id": doc_id, 
            "text": text, 
            "meta": r
        })
    return out


def shard_paths(out_dir: Path, shard_idx: int) -> Tuple[Path, Path]:
    """Get paths for shard files (embeddings NPZ + metadata JSONL)."""
    return out_dir / f"shard_{shard_idx:05d}.npz", out_dir / f"shard_{shard_idx:05d}.jsonl"


def shard_done(out_dir: Path, shard_idx: int) -> bool:
    """Check if shard is already completed."""
    npz, jsonl = shard_paths(out_dir, shard_idx)
    return npz.exists() and jsonl.exists()


def write_shard(out_dir: Path, shard_idx: int, ids: List[str], vecs: np.ndarray):
    """Write completed shard to disk."""
    out_dir.mkdir(parents=True, exist_ok=True)
    npz, jsonl = shard_paths(out_dir, shard_idx)
    
    # Save embeddings as compressed numpy
    np.savez_compressed(npz, embeddings=vecs.astype("float32"))
    
    # Save document IDs as JSONL
    with open(jsonl, "w") as f:
        for doc_id in ids:
            f.write(json.dumps({"id": doc_id}) + "\n")


def iter_shards(items: List[Dict], shard_size: int):
    """Yield (shard_index, shard_items) for processing."""
    total = len(items)
    num_shards = math.ceil(total / shard_size)
    for i in range(num_shards):
        start = i * shard_size
        end = min((i + 1) * shard_size, total)
        yield i, items[start:end]


def extract_documents_from_hierarchy(data: Dict) -> List[Dict]:
    """Extract documents from Florida Statutes hierarchy for embedding."""
    console.print("[blue]Extracting documents from hierarchy...[/blue]")
    
    titles = data if isinstance(data, list) else data.get("titles", [])
    rows = []
    
    for title in titles:
        for chapter in title.get("chapters", []):
            for section in chapter.get("sections", []):
                section_code = section.get("section", "")
                section_name = section.get("name", "")
                citation = section.get("citation", "")
                source_url = section.get("source_url", "")
                
                text = section.get("text")
                
                # Handle both normalized dict structure and plain strings
                if isinstance(text, dict) and "subsections" in text:
                    # Normalized structure with nested subsections
                    for subsection in text.get("subsections", []):
                        label = subsection.get("label", "0")
                        subsection_text = subsection.get("text", "").strip()
                        
                        if subsection_text:  # Only include non-empty text
                            rows.append({
                                "doc_id": f"{title['title']}_{chapter.get('chapter')}_{section_code}_({label})",
                                "text": subsection_text,
                                "title_roman": title["title"],
                                "title_name": title.get("name", ""),
                                "chapter_num": chapter.get("chapter"),
                                "chapter_name": chapter.get("name", ""),
                                "section_code": section_code,
                                "section_name": section_name,
                                "label_path": f"({label})",
                                "citation": citation,
                                "source_url": source_url,
                            })
                else:
                    # Plain string or other format
                    text_content = str(text or "").strip()
                    if text_content:
                        rows.append({
                            "doc_id": f"{title['title']}_{chapter.get('chapter')}_{section_code}_0",
                            "text": text_content,
                            "title_roman": title["title"],
                            "title_name": title.get("name", ""),
                            "chapter_num": chapter.get("chapter"),
                            "chapter_name": chapter.get("name", ""),
                            "section_code": section_code,
                            "section_name": section_name,
                            "label_path": "(0)",
                            "citation": citation,
                            "source_url": source_url,
                        })
    
    console.print(f"[green]Extracted {len(rows)} raw documents[/green]")
    return rows


@app.command("embed")
def embed_cmd(
    input: Path = typer.Option(..., "--in", help="Normalized hierarchy JSON"),
    out_dir: Path = typer.Option(Path("data/faiss"), "--out", help="Output directory"),
    model_name: str = typer.Option("intfloat/e5-small-v2", "--model", help="Embedding model name"),
    device_opt: str = typer.Option("auto", "--device", help="Device: auto|cpu|mps"),
    batch_size: int = typer.Option(None, "--batch-size", help="Batch size (auto: 128 MPS, 64 CPU)"),
    max_seq_len: int = typer.Option(256, "--max-seq-len", help="Max sequence length for speed"),
    shard_size: int = typer.Option(5000, "--shard-size", help="Documents per shard"),
    resume: bool = typer.Option(True, "--resume/--no-resume", help="Skip completed shards"),
):
    """
    Generate embedding shards (NPZ + JSONL). Safe to re-run; will skip completed shards.
    """
    try:
        # Load and extract documents
        console.print(f"[blue]Loading hierarchy from {input}[/blue]")
        data = orjson.loads(open(input, "rb").read())
        raw_docs = extract_documents_from_hierarchy(data)
        docs = normalize_rows(raw_docs)
        
        console.print(f"[green]Documents to embed: {len(docs)}[/green]")
        if not docs:
            console.print("[red]No documents found for embedding![/red]")
            return

        # Setup device and model
        device = detect_device(device_opt)
        if batch_size is None:
            batch_size = 128 if device == "mps" else 64
        
        console.print(f"[cyan]Device: {device} | Batch size: {batch_size} | Max seq length: {max_seq_len}[/cyan]")
        
        model = model_load(model_name, device, max_seq_len)

        # E5 requires prefixes for optimal performance
        def prep_text(text: str) -> str:
            return f"passage: {text}"

        # Setup shard directory
        shard_out = out_dir / "shards"
        shard_out.mkdir(parents=True, exist_ok=True)

        # Process shards
        total_processed = 0
        start_time = time.time()
        
        for shard_idx, chunk in iter_shards(docs, shard_size):
            if resume and shard_done(shard_out, shard_idx):
                total_processed += len(chunk)
                console.print(f"[yellow][skip] shard {shard_idx:05d} ({len(chunk)} docs) - already complete[/yellow]")
                continue

            # Prepare batch data
            ids = [d["id"] for d in chunk]
            texts = [prep_text(d["text"]) for d in chunk]
            
            # Generate embeddings with timing
            shard_start = time.time()
            console.print(f"[blue]Processing shard {shard_idx:05d} ({len(chunk)} docs)...[/blue]")
            
            with torch.no_grad():
                embeddings = model.encode(
                    texts,
                    batch_size=batch_size,
                    show_progress_bar=True,
                    normalize_embeddings=True,  # L2 normalize for cosine similarity
                    convert_to_numpy=True,
                )
            
            # Save shard
            write_shard(shard_out, shard_idx, ids, embeddings)
            
            shard_time = time.time() - shard_start
            total_processed += len(chunk)
            
            console.print(f"[green][ok] shard {shard_idx:05d}: {len(chunk)} docs in {shard_time:.1f}s | total: {total_processed}[/green]")

        total_time = time.time() - start_time
        console.print(f"[bold green]Embedding complete: {total_processed} docs in {total_time:.1f}s[/bold green]")

        # Save metadata for finalize step
        embedding_dim = int(embeddings.shape[1]) if len(docs) > 0 else 384
        meta = {
            "model": model_name,
            "dim": embedding_dim,
            "normalize": True,
            "count": len(docs),
            "device": device,
            "batch_size": batch_size,
            "max_seq_len": max_seq_len,
            "created_at": datetime.now(timezone.utc).isoformat()
        }
        
        meta_file = out_dir / "meta.json"
        meta_file.write_text(json.dumps(meta, indent=2))
        console.print(f"[green]Metadata saved to {meta_file}[/green]")

    except Exception as e:
        console.print(f"[red]Embedding failed: {e}[/red]")
        import traceback
        traceback.print_exc()
        raise typer.Exit(1)


@app.command("finalize")
def finalize_cmd(
    out_dir: Path = typer.Option(Path("data/faiss"), "--out", help="Output directory with shards"),
):
    """
    Merge all shards into a single FAISS index and write document IDs.
    """
    try:
        shard_dir = out_dir / "shards"
        meta_file = out_dir / "meta.json"
        
        if not meta_file.exists():
            console.print(f"[red]No metadata file found at {meta_file}[/red]")
            console.print("[yellow]Run 'embed' command first[/yellow]")
            raise typer.Exit(1)
        
        # Load metadata
        meta = json.loads(meta_file.read_text())
        dim = meta["dim"]
        
        console.print(f"[blue]Finalizing index with {meta['count']} documents (dim={dim})[/blue]")
        
        # Create FAISS index (IndexFlatIP for cosine similarity with normalized vectors)
        index = faiss.IndexFlatIP(dim)
        
        all_ids = []
        shard_count = 0
        
        # Process shards in order
        for npz_path in sorted(shard_dir.glob("shard_*.npz")):
            jsonl_path = npz_path.with_suffix(".jsonl")
            
            if not jsonl_path.exists():
                console.print(f"[red]Missing JSONL file: {jsonl_path}[/red]")
                continue
            
            # Load embeddings and add to index
            shard_data = np.load(npz_path)
            embeddings = shard_data["embeddings"].astype("float32")
            index.add(embeddings)
            
            # Load document IDs
            with open(jsonl_path) as f:
                shard_ids = [json.loads(line)["id"] for line in f if line.strip()]
            all_ids.extend(shard_ids)
            
            shard_count += 1
            console.print(f"[blue]Added shard {shard_count}: {len(embeddings)} vectors[/blue]")
        
        if index.ntotal == 0:
            console.print("[red]No embeddings found in shards![/red]")
            raise typer.Exit(1)
        
        # Save final FAISS index
        index_path = out_dir / "index.faiss"
        faiss.write_index(index, str(index_path))
        console.print(f"[green]FAISS index saved: {index_path}[/green]")
        
        # Save document IDs
        ids_path = out_dir / "ids.jsonl"
        with open(ids_path, "w") as f:
            for doc_id in all_ids:
                f.write(f"{doc_id}\n")
        console.print(f"[green]Document IDs saved: {ids_path}[/green]")
        
        # Update metadata with final stats
        meta.update({
            "finalized_at": datetime.now(timezone.utc).isoformat(),
            "final_vector_count": int(index.ntotal),
            "shards_processed": shard_count
        })
        
        # Save updated metadata as both meta.json and the schema-compliant version
        meta_file.write_text(json.dumps(meta, indent=2))
        
        # Create schema-compliant metadata for compatibility
        index_metadata = IndexMetadata(
            model_name=meta["model"],
            dimension=meta["dim"],
            normalize=meta["normalize"],
            index_type="IndexFlatIP",
            created_at=datetime.fromisoformat(meta["created_at"].replace('Z', '+00:00')),
            num_vectors=index.ntotal,
            version="2.0"
        )
        
        schema_meta_file = out_dir / "metadata.json"
        with open(schema_meta_file, 'wb') as f:
            f.write(orjson.dumps(
                index_metadata.model_dump(),
                option=orjson.OPT_INDENT_2
            ))
        
        console.print(f"[bold green]Index finalized: {index.ntotal} vectors (dim={dim})[/bold green]")
        console.print(f"[green]Processed {shard_count} shards successfully[/green]")
        
        # Display file sizes
        index_size_mb = index_path.stat().st_size / (1024 * 1024)
        console.print(f"[cyan]Index size: {index_size_mb:.1f} MB[/cyan]")

    except Exception as e:
        console.print(f"[red]Finalize failed: {e}[/red]")
        import traceback
        traceback.print_exc()
        raise typer.Exit(1)


@app.command("build")
def build_cmd(
    input_file: Path = typer.Option(..., "--in", help="Input JSON hierarchy"),
    output_dir: Path = typer.Option("data/faiss", "--out", help="Output directory"),
    model: str = typer.Option("intfloat/e5-small-v2", help="Embedding model"),
    device: str = typer.Option("auto", help="Device: auto|cpu|mps"),
    batch_size: int = typer.Option(None, help="Batch size"),
    max_seq_len: int = typer.Option(256, help="Max sequence length"),
    shard_size: int = typer.Option(5000, help="Shard size"),
    force_rebuild: bool = typer.Option(False, help="Force rebuild"),
):
    """
    Complete build: embed + finalize in one command (convenience wrapper).
    """
    if not force_rebuild and (output_dir / "index.faiss").exists():
        console.print(f"[yellow]Index exists at {output_dir}. Use --force-rebuild to overwrite.[/yellow]")
        return
    
    console.print("[bold blue]Starting complete build process...[/bold blue]")
    
    # Phase 1: Embed
    console.print("\n[bold cyan]Phase 1: Generate embeddings[/bold cyan]")
    embed_cmd(input_file, output_dir, model, device, batch_size, max_seq_len, shard_size, True)
    
    # Phase 2: Finalize  
    console.print("\n[bold cyan]Phase 2: Assemble FAISS index[/bold cyan]")
    finalize_cmd(output_dir)
    
    console.print("\n[bold green]Complete build finished![/bold green]")


@app.command("stats")
def stats_cmd(
    index_dir: Path = typer.Option("data/faiss", help="Index directory")
):
    """Show detailed index statistics."""
    try:
        meta_file = index_dir / "meta.json"
        if not meta_file.exists():
            console.print(f"[red]No metadata found at {meta_file}[/red]")
            return
        
        meta = json.loads(meta_file.read_text())
        
        console.print("[bold blue]FAISS Index Statistics[/bold blue]")
        console.print(f"Model: {meta['model']}")
        console.print(f"Dimensions: {meta['dim']}")
        console.print(f"Documents: {meta.get('final_vector_count', meta['count']):,}")
        console.print(f"Device: {meta.get('device', 'unknown')}")
        console.print(f"Batch Size: {meta.get('batch_size', 'unknown')}")
        console.print(f"Max Seq Length: {meta.get('max_seq_len', 'unknown')}")
        console.print(f"Created: {meta.get('created_at', 'unknown')}")
        
        if "finalized_at" in meta:
            console.print(f"Finalized: {meta['finalized_at']}")
            console.print(f"Shards Processed: {meta.get('shards_processed', 'unknown')}")
        
        # File sizes
        index_file = index_dir / "index.faiss"
        if index_file.exists():
            size_mb = index_file.stat().st_size / (1024 * 1024)
            console.print(f"Index Size: {size_mb:.1f} MB")
        
        ids_file = index_dir / "ids.jsonl" 
        if ids_file.exists():
            size_mb = ids_file.stat().st_size / (1024 * 1024)
            console.print(f"IDs Size: {size_mb:.1f} MB")
            
        # Shard info
        shard_dir = index_dir / "shards"
        if shard_dir.exists():
            shards = list(shard_dir.glob("shard_*.npz"))
            console.print(f"Shards: {len(shards)}")
            
    except Exception as e:
        console.print(f"[red]Stats failed: {e}[/red]")


if __name__ == "__main__":
    app()