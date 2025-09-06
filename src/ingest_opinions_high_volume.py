#!/usr/bin/env python3
"""
High-volume ingestion of § 901.36(2) opinions using parallel Playwright automation.
"""
from __future__ import annotations
import json
import time
import hashlib
import httpx
import orjson
import argparse
from urllib.parse import urlparse, urljoin
from pathlib import Path

# Setup paths
RAW = Path("data/opinions/raw")
RAW.mkdir(parents=True, exist_ok=True)
IDX = RAW / "index.jsonl"
UA = "FL-LegalAuthorities/1.0 (+public-courts-only)"

def _hash(url: str) -> str:
    return hashlib.sha256(url.encode()).hexdigest()[:16]

def _abs(base_url: str, href: str) -> str:
    """Resolve relative links against the listing host."""
    return urljoin(base_url, href)

def write_raw(url: str, title: str, content: bytes, ext: str):
    """Write raw document to disk with index entry."""
    h = _hash(url)
    p = RAW / f"{h}{ext}"
    
    if not p.exists():
        mode = "wb" if ext == ".pdf" else "w"
        with open(p, mode) as f:
            f.write(content if ext == ".pdf" else content.decode("utf-8", "ignore"))
    
    with open(IDX, "ab") as f:
        f.write(orjson.dumps({"hash": p.stem, "url": url, "title": title, "ts": time.time()}) + b"\n")

def fetch(url: str) -> tuple[bytes, str]:
    """Fetch document content with error handling."""
    with httpx.Client(timeout=30, headers={"User-Agent": UA}) as client:
        r = client.get(url, follow_redirects=True)
        r.raise_for_status()
        ct = r.headers.get("Content-Type", "").lower()
        return r.content, ct

def process_harvest_results(results: list, verbose: bool = False):
    """Process search results and download documents."""
    seen = set()
    total_downloaded = 0
    
    for result in results:
        if result["status"] != "success":
            continue
            
        topic = result["topic"]
        items = result.get("items", [])
        
        if verbose:
            print(f"[DOWNLOAD] Processing {len(items)} items from topic '{topic}'")
        
        for item in items:
            link = item.links.get("pdf") or item.links.get("html")
            if not link:
                continue
                
            # Build absolute URL
            if link.startswith("/"):
                abs_url = f"https://supremecourt.flcourts.gov{link}"
            elif link.startswith("http"):
                abs_url = link
            else:
                abs_url = f"https://supremecourt.flcourts.gov/{link}"
            
            if abs_url in seen:
                continue
            seen.add(abs_url)
            
            try:
                data, ct = fetch(abs_url)
                
                # Determine file type and filter content
                if "pdf" in ct or abs_url.lower().endswith(".pdf"):
                    write_raw(abs_url, item.case_style or "Opinion", data, ".pdf")
                    total_downloaded += 1
                elif ("html" in ct or "text/html" in ct):
                    # Only save HTML if it looks like an opinion
                    if b"Opinion" in data or b"Case No" in data or b"Case Number" in data:
                        write_raw(abs_url, item.case_style or "Opinion", data, ".html")
                        total_downloaded += 1
                        
            except Exception as e:
                if verbose:
                    print(f"[DOWNLOAD] Failed to fetch {abs_url}: {e}")
                continue
    
    print(f"[DOWNLOAD] Successfully downloaded {total_downloaded} documents")
    return total_downloaded

def main():
    """Main high-volume harvest execution."""
    parser = argparse.ArgumentParser(description="High-volume § 901.36(2) opinion harvest")
    parser.add_argument("--workers", type=int, default=3, help="Parallel browser workers")
    parser.add_argument("--pages", type=int, default=10, help="Max pages per topic")
    parser.add_argument("--delay", type=float, default=2.0, help="Delay between topic starts")
    parser.add_argument("--verbose", action="store_true", help="Verbose output")
    parser.add_argument("--resume", action="store_true", help="Resume from progress file")
    parser.add_argument("--test", action="store_true", help="Test with 3 topics only")
    args = parser.parse_args()
    
    # Import MCP components
    import sys
    sys.path.insert(0, "tools/flcourt-mcp")
    from src.flcourt.parallel_harvest import parallel_harvest, get_high_volume_topics
    
    # Get topics list
    if args.test:
        topics = ["901.36(2)", "violation 901.36(2)", "charged 901.36(2)"]
        print("[TEST MODE] Using 3 test topics only")
    else:
        topics = get_high_volume_topics()
    
    print(f"[HARVEST] Starting high-volume harvest:")
    print(f"  Topics: {len(topics)}")
    print(f"  Workers: {args.workers}")
    print(f"  Max pages per topic: {args.pages}")
    print(f"  Request delay: {args.delay}s")
    
    start_time = time.time()
    
    try:
        # Execute parallel harvest
        results = parallel_harvest(
            topics=topics,
            max_workers=args.workers,
            max_pages=args.pages,
            request_delay=args.delay
        )
        
        # Process results and download documents
        downloaded = process_harvest_results(results, verbose=args.verbose)
        
        # Summary
        elapsed = time.time() - start_time
        successful = len([r for r in results if r["status"] == "success"])
        total_unique = sum(r.get("unique_documents", 0) for r in results if r["status"] == "success")
        
        print(f"\n{'='*60}")
        print(f"HIGH-VOLUME HARVEST COMPLETE")
        print(f"{'='*60}")
        print(f"Elapsed time: {elapsed/60:.1f} minutes")
        print(f"Topics processed: {len(results)}")
        print(f"Successful searches: {successful}")
        print(f"Unique documents found: {total_unique}")
        print(f"Documents downloaded: {downloaded}")
        print(f"Average throughput: {total_unique/(elapsed/60):.1f} docs/minute")
        
    except KeyboardInterrupt:
        print(f"\n[HARVEST] Interrupted by user - progress saved")
    except Exception as e:
        print(f"\n[HARVEST] Error: {e}")
        raise

if __name__ == "__main__":
    main()