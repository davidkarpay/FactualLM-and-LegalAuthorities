#!/usr/bin/env python3
"""
Ingest from offline fixtures for testing pipeline without network dependency.
"""
from __future__ import annotations
import orjson, time, hashlib
from pathlib import Path
from urllib.parse import urljoin

RAW = Path("data/opinions/raw")
RAW.mkdir(parents=True, exist_ok=True)
IDX = RAW / "index.jsonl"

def _hash(url: str) -> str: 
    return hashlib.sha256(url.encode()).hexdigest()[:16]

def _write(url: str, title: str, blob: bytes, ext: str):
    p = RAW / f"{_hash(url)}{ext}"
    if not p.exists():
        with open(p, "wb") as f: 
            f.write(blob)
    with open(IDX, "ab") as f:
        f.write(orjson.dumps({"hash": p.stem, "url": url, "title": title, "ts": time.time()}) + b"\n")

def main():
    base = Path("tools/flcourt-mcp/fixtures")
    
    # Simulate listings: resolve relative PDF/HTML into "https://supremecourt.flcourts.gov/..."
    for lf in (base / "listings").glob("*.html"):
        html = lf.read_text("utf-8", "ignore")
        
        # Determine host based on filename
        if "fsc" in lf.name:
            host = "https://supremecourt.flcourts.gov/"
        elif "3dca" in lf.name:
            host = "https://3dca.flcourts.gov/"
        elif "4dca" in lf.name:
            host = "https://4dca.flcourts.gov/"
        else:
            host = "https://supremecourt.flcourts.gov/"
        
        # Naive scan: take hrefs ending pdf/html and materialize opinion stubs
        import re
        for m in re.finditer(r'href="([^"]+?\.(?:pdf|html))"', html, re.I):
            u = urljoin(host, m.group(1))
            
            # Use the opinion stub for both pdf/html (we use .html here)
            blob = (base / "opinions" / "opinion_stub.html").read_bytes()
            _write(u, "Fixture Opinion", blob, ".html")
    
    print(f"Fixture ingestion complete - check {RAW}")

if __name__ == "__main__":
    main()