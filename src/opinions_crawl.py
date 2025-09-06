#!/usr/bin/env python3
"""
Crawl Florida appellate court opinions with robots.txt respect and rate limiting.
"""

import asyncio
import hashlib
import json
import time
from pathlib import Path
from typing import List, Dict, Optional
from urllib.parse import urlparse, urljoin, urlencode
from urllib import robotparser
import urllib.parse

import httpx
from bs4 import BeautifulSoup
from tenacity import retry, stop_after_attempt, wait_exponential
import orjson

from opinion_sources import FSC_UNIFIED_SEARCH, DCA_LIST, TOPIC_QUERIES

# User agent for polite crawling
USER_AGENT = "FL-LegalAuthorities/1.0 (+public Florida courts only)"
HEADERS = {"User-Agent": USER_AGENT}

# Data directory
DATA_DIR = Path("data/opinions")
RAW_DIR = DATA_DIR / "raw"
JSON_DIR = DATA_DIR / "json"

def _host(url: str) -> str:
    """Extract normalized host from URL."""
    try:
        return urlparse(url).netloc.lower().replace("www.", "")
    except Exception:
        return ""

def allowed(url: str) -> bool:
    """Check if URL is on allowed public hosts."""
    try:
        from opinion_sources import ALLOWED_HOSTS
        parsed = urlparse(url)
        host = parsed.netloc.lower()
        for allowed_host in ALLOWED_HOSTS:
            if host == allowed_host or host.endswith('.' + allowed_host):
                return True
        return False
    except Exception:
        return False

# --- robots.txt cache (per host) ---
_ROBOTS_CACHE: dict[str, robotparser.RobotFileParser] = {}

async def robots_can_fetch(client: httpx.AsyncClient, url: str, ua: str = USER_AGENT) -> bool:
    """
    Return True if robots.txt allows fetching url for ua.
    If robots.txt is missing/unparseable, default to True.
    """
    try:
        parsed = urlparse(url)
        host = parsed.netloc.lower().replace("www.", "")
        if host not in _ROBOTS_CACHE:
            robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
            try:
                r = await client.get(robots_url, headers=HEADERS, timeout=10)
                txt = r.text if r.status_code == 200 else ""
            except Exception:
                txt = ""
            rp = robotparser.RobotFileParser()
            if txt:
                rp.parse(txt.splitlines())
            else:
                # No robots.txt → allow by convention
                rp.parse(["User-agent: *", "Allow: /"])
            _ROBOTS_CACHE[host] = rp
        rp = _ROBOTS_CACHE[host]
        return rp.can_fetch(ua, url)
    except Exception:
        return True

# --- simple global rate limiter ---
class RateLimiter:
    def __init__(self, rps: float = 1.0):
        self.interval = 1.0 / max(0.01, rps)
        self._last = 0.0
        self._lock = asyncio.Lock()
    
    async def wait(self):
        async with self._lock:
            now = time.monotonic()
            wait = max(0.0, self._last + self.interval - now)
            if wait > 0:
                await asyncio.sleep(wait)
            self._last = time.monotonic()

RATE_LIMITER = RateLimiter(1.0)

@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=4, max=10))
async def fetch(client: httpx.AsyncClient, url: str) -> str:
    """Fetch URL with retry logic, robots.txt check, and rate limiting."""
    if not allowed(url):
        raise RuntimeError(f"Blocked non-public host: {url}")
    if not await robots_can_fetch(client, url):
        raise RuntimeError(f"Robots disallow: {url}")
    await RATE_LIMITER.wait()
    r = await client.get(url, headers=HEADERS, timeout=30)
    r.raise_for_status()
    return r.text

async def fetch_bin(client: httpx.AsyncClient, url: str) -> bytes:
    """Fetch binary content with retry logic."""
    if not allowed(url):
        raise RuntimeError(f"Blocked non-public host: {url}")
    if not await robots_can_fetch(client, url):
        raise RuntimeError(f"Robots disallow: {url}")
    await RATE_LIMITER.wait()
    r = await client.get(url, headers=HEADERS, timeout=60)
    r.raise_for_status()
    return r.content

def content_hash(content: bytes) -> str:
    """SHA256 hash for deduplication."""
    return hashlib.sha256(content).hexdigest()

def save_raw(url: str, content: str | bytes) -> Path:
    """Save raw HTML or PDF content."""
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    
    if isinstance(content, str):
        content = content.encode('utf-8')
    
    # Use URL hash as filename
    url_hash = hashlib.sha256(url.encode()).hexdigest()[:16]
    ext = ".pdf" if b"%PDF" in content[:8] else ".html"
    path = RAW_DIR / f"{url_hash}{ext}"
    
    path.write_bytes(content)
    return path

def norm_ws(s: str) -> str:
    """Normalize whitespace."""
    return " ".join(s.split()) if s else ""

def parse_listing_links(html: str, base_url: str) -> List[Dict]:
    """Extract candidate opinion links + metadata from generic listing pages."""
    soup = BeautifulSoup(html, "html.parser")
    rows = []
    
    # Primary: obvious opinion PDFs/links
    for a in soup.select('a[href$=".pdf"], a[aria-label*="Opinion" i], a[title*="Opinion" i], a[href*="Opinion" i]'):
        href = a.get("href", "")
        url = urljoin(base_url, href)
        if not allowed(url): 
            continue
        txt = norm_ws(a.get_text()) or "Opinion"
        rows.append({"title": txt, "url": url, "source": base_url})
    
    # Fallback: opinion tables where PDF lives in a cell
    for tr in soup.select("table tr"):
        cells = [norm_ws(td.get_text()) for td in tr.select("td,th")]
        if not cells: 
            continue
        if any("opinion" in (c or "").lower() for c in cells):
            for a in tr.select('a[href$=".pdf"]'):
                url = urljoin(base_url, a.get("href", ""))
                if allowed(url):
                    rows.append({"title": "Opinion", "url": url, "source": base_url})
    
    return rows

async def download_one(client: httpx.AsyncClient, item: Dict) -> Optional[Path]:
    """Download a single opinion."""
    url = item["url"]
    if not allowed(url):
        return None
    
    try:
        if not await robots_can_fetch(client, url):
            # print(f"Robots disallow: {url}")
            return None
        await RATE_LIMITER.wait()
        
        # Route by content type
        r = await client.get(url, headers=HEADERS, timeout=60, follow_redirects=True)
        r.raise_for_status()
        ct = r.headers.get("Content-Type", "").lower()
        
        if "pdf" in ct or url.lower().endswith(".pdf"):
            content = r.content
            path = save_raw(url, content)
        else:
            content = r.text
            path = save_raw(url, content)
        
        # Write provenance to index
        idx = RAW_DIR / "index.jsonl"
        rec = {"hash": path.stem, "url": url, "title": item.get("title", ""), "ts": time.time()}
        with open(idx, "ab") as f:
            f.write(orjson.dumps(rec) + b"\n")
        
        # Save metadata
        JSON_DIR.mkdir(parents=True, exist_ok=True)
        meta = {
            **item,
            'content_type': 'pdf' if ("pdf" in ct or url.lower().endswith(".pdf")) else 'html',
            'content_hash': content_hash(content if isinstance(content, bytes) else content.encode()),
            'size': len(content),
            'path': str(path)
        }
        meta_path = JSON_DIR / f"{path.stem}_meta.json"
        meta_path.write_text(json.dumps(meta, indent=2))
        
        return path
    except Exception as e:
        print(f"Error downloading {url}: {e}")
        return None

def _build_url(base: str, i: int, limit: int, query: str|None, supports_query: bool) -> str:
    from urllib.parse import urlencode
    params = {"limit": limit, "offset": i*limit}
    if supports_query and query:
        params["query"] = query
    # Many court embeds want a view/searchtype (and sometimes scopes) for opinion lists
    host = _host(base)
    if "supremecourt.flcourts.gov" in host:
        params.setdefault("searchtype","opinions")
        params.setdefault("view","embed_custom")
        params.setdefault("show_scopes", 1)
        params.setdefault("scopes[]","supreme_court")
    if "3dca.flcourts.gov" in host:
        params.setdefault("searchtype","opinions")
        params.setdefault("view","embed_custom")
    if "4dca.flcourts.gov" in host:
        params.setdefault("searchtype","opinions")
        params.setdefault("view","embed_custom")
        params.setdefault("show_scopes", 1)
        params.setdefault("scopes[]","fourth_district_court_of_appeal")
    sep = "&" if "?" in base else "?"
    return f"{base}{sep}{urlencode(params)}"

async def harvest_listings(
    client: httpx.AsyncClient, 
    base: str, 
    query: str | None = None,
    limit: int = 50,
    pages: int = 4,
    supports_query: bool = False,
    verbose: bool = False
) -> List[Dict]:
    """Harvest opinion listings from court website."""
    out = []
    host = _host(base)
    for i in range(pages):
        url = _build_url(base, i, limit, query, supports_query)
        if verbose: 
            print(f"[harvest][{host}] {url}")
        if not allowed(url): 
            continue
        
        try:
            try:
                html = await fetch(client, url)
            except RuntimeError as e:
                # Robots disallow → skip this page quietly
                # print(f"[robots] {e}")
                continue
            save_raw(url, html)
            links = parse_listing_links(html, base)
            if verbose: 
                print(f"[harvest][{host}] found_links={len(links)}")
            out += links
        except Exception:
            continue
    
    return out

async def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--topics", action="store_true", help="Topic-seeded batches first")
    ap.add_argument("--full", action="store_true", help="Harvest multiple pages per court")
    ap.add_argument("--limit", type=int, default=50)
    ap.add_argument("--pages", type=int, default=4)
    ap.add_argument("--rps", type=float, default=1.0, help="Global requests per second (politeness)")
    ap.add_argument("--verbose", action="store_true", help="Print built URLs and per-page link counts")
    args = ap.parse_args()
    
    async with httpx.AsyncClient(timeout=30) as client:
        global RATE_LIMITER
        RATE_LIMITER = RateLimiter(args.rps)
        
        items = []
        
        # Topic-seeded crawling
        if args.topics:
            print(f"Starting topic-seeded crawl with {len(TOPIC_QUERIES)} queries...")
            for q in TOPIC_QUERIES:
                print(f"  Query: {q[:50]}...")
                # FSC unified (supports query)
                items += await harvest_listings(
                    client, FSC_UNIFIED_SEARCH, 
                    query=q, limit=args.limit, pages=1, supports_query=True, verbose=args.verbose
                )
                # DCAs
                for code, base, qok in DCA_LIST:
                    items += await harvest_listings(
                        client, base, 
                        query=q, limit=args.limit, pages=1, supports_query=qok, verbose=args.verbose
                    )
        
        # Full harvest
        if args.full:
            print(f"Starting full harvest ({args.pages} pages per court)...")
            items += await harvest_listings(
                client, FSC_UNIFIED_SEARCH,
                query=None, limit=args.limit, pages=args.pages, supports_query=True, verbose=args.verbose
            )
            for code, base, qok in DCA_LIST:
                print(f"  Harvesting {code}...")
                items += await harvest_listings(
                    client, base,
                    query=None, limit=args.limit, pages=args.pages, supports_query=False, verbose=args.verbose
                )
        
        # Deduplicate by URL
        seen = set()
        unique_items = []
        for item in items:
            if item['url'] not in seen:
                seen.add(item['url'])
                unique_items.append(item)
        
        print(f"Found {len(unique_items)} unique opinions to download")
        
        # Download opinions
        if unique_items:
            print(f"Downloading opinions at {args.rps} requests/second...")
            results = await asyncio.gather(
                *[download_one(client, item) for item in unique_items],
                return_exceptions=True
            )
            
            successful = [r for r in results if isinstance(r, Path)]
            print(f"Successfully downloaded {len(successful)} opinions")
            
            # Save manifest
            manifest_path = JSON_DIR / "manifest.json"
            manifest_path.write_text(json.dumps({
                'timestamp': time.time(),
                'items': unique_items,
                'downloaded': len(successful),
                'args': vars(args)
            }, indent=2))
            
            print(f"Manifest saved to {manifest_path}")

if __name__ == "__main__":
    asyncio.run(main())