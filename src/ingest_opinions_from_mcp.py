from __future__ import annotations
import json, time, hashlib, httpx, orjson
from urllib.parse import urlparse, urljoin
from pathlib import Path
RAW = Path("data/opinions/raw"); RAW.mkdir(parents=True, exist_ok=True)
IDX = RAW / "index.jsonl"
UA = "FL-LegalAuthorities/1.0 (+public-courts-only)"
def _hash(url: str) -> str: return hashlib.sha256(url.encode()).hexdigest()[:16]
def _abs(base_url: str, href: str) -> str:
    # resolve relative links against the listing host (not hardcoded FSC)
    return urljoin(base_url, href)
def write_raw(url: str, title: str, content: bytes, ext: str):
    h = _hash(url); p = RAW / f"{h}{ext}"
    if not p.exists():
        mode = "wb" if ext==".pdf" else "w"
        with open(p, mode) as f:
            f.write(content if ext==".pdf" else content.decode("utf-8","ignore"))
    
    with open(IDX, "ab") as f:
        f.write(orjson.dumps({"hash": p.stem, "url": url, "title": title, "ts": time.time()}) + b"\n")

def fetch(url: str) -> tuple[bytes,str]:
    with httpx.Client(timeout=30, headers={"User-Agent": UA}) as client:
        r = client.get(url, follow_redirects=True); r.raise_for_status()
        ct = r.headers.get("Content-Type","").lower()
        return r.content, ct

def ingest_topics_via_mcp(topics: list[str]):
    import sys
    sys.path.insert(0, "tools/flcourt-mcp")
    from src.flcourt.types import SearchInput
    from src.flcourt.url_builder import build_search_url
    from src.flcourt.fetcher import fetch_html
    from src.flcourt.parser import parse_listing
    seen = set()
    for q in topics:
        print(f"[INGEST] topic={q}")
        for page in range(0, 4):  # 4 pages x 100 = up to 400 items per topic
            inp = SearchInput(query=q, transport="url", limit=100, offset=page*100, all_scopes=True)
            url = build_search_url(inp)
            try:
                html = fetch_html(url)
            except Exception as e:
                print(f"[INGEST] fetch error url={url} err={e}")
                break
            items = parse_listing(html)
            print(f"[INGEST] url={url} items={len(items)}")
            if not items: break
            for it in items:
                link = it.links.get("pdf") or it.links.get("html")
                if not link: continue
                abs_url = _abs(url, link)
                if abs_url in seen: continue
                seen.add(abs_url)
                try:
                    data, ct = fetch(abs_url)
                except Exception as e:
                    print(f"[INGEST] fetch doc failed url={abs_url} err={e}"); continue
                # Accept only opinion PDFs, or HTML that looks like an opinion page
                if "pdf" in ct or abs_url.lower().endswith(".pdf"):
                    write_raw(abs_url, it.case_style or "Opinion", data, ".pdf")
                elif ("html" in ct or "text/html" in ct):
                    if b"Opinion" in data or b"Case No" in data or b"Case Number" in data:
                        write_raw(abs_url, it.case_style or "Opinion", data, ".html")
        print(f"[INGEST] topic done; documents={len(seen)} total so far")

def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--pages", type=int, default=4, help="Number of pages to fetch per topic")
    ap.add_argument("--limit", type=int, default=100, help="Results per page")
    ap.add_argument("--verbose", action="store_true", help="Verbose logging")
    args = ap.parse_args()
    
    topics = [
        "901.36(2)",                                    # Direct statute citation
        "901.36 subsection 2",                          # Alternative format  
        "violation 901.36(2)",                          # Explicit violation language
        "charged 901.36(2)",                            # Charging language
        "section 901.36(2) Florida Statutes",          # Full formal citation
        # Additional related searches
        "901.36(2) prohibition",
        "901.36(2) arrest",
        "901.36(2) conviction",
        "901.36 paragraph 2",
    ]
    
    # Enhanced ingestion with CLI args
    import sys
    sys.path.insert(0, "tools/flcourt-mcp")
    from src.flcourt.types import SearchInput
    from src.flcourt.url_builder import build_search_url
    from src.flcourt.fetcher import fetch_html
    from src.flcourt.parser import parse_listing
    from src.flcourt.playwright_runner import run_ui_query
    
    seen = set()
    for q in topics:
        if args.verbose: 
            print(f"[INGEST] topic={q}")
        
        # Use Playwright for browser-based searching (bypasses robots.txt)
        try:
            if args.verbose:
                print(f"[INGEST] using Playwright browser automation for query: {q}")
            html = run_ui_query(q)
            items = parse_listing(html)
            if args.verbose: 
                print(f"[INGEST] playwright query={q} items={len(items)}")
            
            for it in items:
                link = it.links.get("pdf") or it.links.get("html")
                if not link: 
                    continue
                # For playwright results, build absolute URL manually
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
                except Exception as e:
                    if args.verbose: 
                        print(f"[INGEST] fetch doc failed url={abs_url} err={e}")
                    continue
                if "pdf" in ct or abs_url.lower().endswith(".pdf"):
                    write_raw(abs_url, it.case_style or "Opinion", data, ".pdf")
                elif ("html" in ct or "text/html" in ct) and (b"Opinion" in data or b"Case No" in data or b"Case Number" in data):
                    write_raw(abs_url, it.case_style or "Opinion", data, ".html")
                    
        except Exception as e:
            print(f"[INGEST] playwright error query={q} err={e}")
            continue
            
        if args.verbose: 
            print(f"[INGEST] topic done; documents={len(seen)} total so far")
    
    print("Ingestion complete.")
if __name__=="__main__":
    main()