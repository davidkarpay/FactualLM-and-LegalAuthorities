#!/usr/bin/env python3
"""
Ingest local PDF files into the opinions pipeline.
"""

import json
import shutil
from pathlib import Path
from datetime import datetime

def main():
    """Copy local PDFs and create index for pipeline processing."""
    
    # Paths
    downloads_dir = Path("/Users/davidluciankarpay/Downloads")
    raw_dir = Path("data/opinions/raw")
    raw_dir.mkdir(parents=True, exist_ok=True)
    
    # PDF files to process
    pdf_files = [
        "Opinion_SC2023-0058 (2).pdf",
        "Opinion_SC2023-1077 (1).pdf", 
        "Opinion_SC2023-0058 (1).pdf",
        "Opinion_SC2025-1127 & SC2025-1128.pdf",
        "Opinion_SC2025-1040.pdf",
        "Opinion_SC2025-0019.pdf",
        "FL-Bar-Ethics-Op-24-1.pdf"
    ]
    
    # Create index entries
    index_entries = []
    copied = 0
    
    for pdf_name in pdf_files:
        src_path = downloads_dir / pdf_name
        
        if not src_path.exists():
            print(f"Warning: {src_path} not found, skipping...")
            continue
        
        # Generate hash-like identifier from filename
        # Remove spaces and special chars for cleaner IDs
        clean_name = pdf_name.replace(" ", "_").replace("(", "").replace(")", "").replace("&", "and")
        doc_id = clean_name.replace(".pdf", "")
        
        # Copy to raw directory
        dst_path = raw_dir / f"{doc_id}.pdf"
        shutil.copy2(src_path, dst_path)
        print(f"Copied: {pdf_name} → {dst_path.name}")
        
        # Create index entry
        entry = {
            "hash": doc_id,
            "url": f"file:///{src_path}",
            "title": pdf_name.replace(".pdf", "").replace("_", " "),
            "ts": int(datetime.now().timestamp())
        }
        index_entries.append(entry)
        copied += 1
    
    # Write index file
    index_path = raw_dir / "index.jsonl"
    with open(index_path, "w") as f:
        for entry in index_entries:
            f.write(json.dumps(entry) + "\n")
    
    print(f"\nIngested {copied} PDFs")
    print(f"Index written to: {index_path}")
    print(f"Raw files in: {raw_dir}")
    
    return copied

if __name__ == "__main__":
    main()