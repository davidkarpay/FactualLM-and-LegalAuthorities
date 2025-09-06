"""
Florida Statutes crawler - discovers and extracts the complete hierarchy.

Crawls the Florida Senate's official 2024 statutes site respecting robots.txt,
implements politeness (1 req/sec), and provides resumable crawling with HTML caching.
"""

import asyncio
import hashlib
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Set
from urllib.parse import urljoin, urlparse

import httpx
import orjson
import typer
from bs4 import BeautifulSoup
from rich.console import Console
from rich.progress import Progress, TaskID
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type
from tqdm import tqdm

from schema import (
    StatutesHierarchy, Title, Chapter, RawSection, Part
)

# Constants
BASE_URL = "https://www.flsenate.gov/Laws/Statutes/2024"
REQUEST_DELAY = 1.0  # Seconds between requests (respecting robots.txt)
USER_AGENT = "FL-Statutes-Crawler/1.0 (Educational/Legal Research)"

# Regex patterns for robust parsing
CHAPTER_HREF_RE = re.compile(r"/Laws/Statutes/2024/Chapter(\d+)(?:/|$)", re.I)
SECTION_HEAD_RE = re.compile(r"^\s*(\d{1,4}\.\d{3,4}[A-Za-z]?)\s+(.+)$")  # 97.012 Secretary...

# Roman numeral mapping for titles
ROMAN_NUMERALS = {
    1: "I", 2: "II", 3: "III", 4: "IV", 5: "V", 6: "VI", 7: "VII", 8: "VIII", 9: "IX", 10: "X",
    11: "XI", 12: "XII", 13: "XIII", 14: "XIV", 15: "XV", 16: "XVI", 17: "XVII", 18: "XVIII", 
    19: "XIX", 20: "XX", 21: "XXI", 22: "XXII", 23: "XXIII", 24: "XXIV", 25: "XXV", 26: "XXVI",
    27: "XXVII", 28: "XXVIII", 29: "XXIX", 30: "XXX", 31: "XXXI", 32: "XXXII", 33: "XXXIII",
    34: "XXXIV", 35: "XXXV", 36: "XXXVI", 37: "XXXVII", 38: "XXXVIII", 39: "XXXIX", 40: "XL",
    41: "XLI", 42: "XLII", 43: "XLIII", 44: "XLIV", 45: "XLV", 46: "XLVI", 47: "XLVII", 
    48: "XLVIII", 49: "XLIX"
}

console = Console()
app = typer.Typer()


def _title_url(n: int) -> str:
    """Generate Title URL for given title number."""
    return f"https://www.flsenate.gov/Laws/Statutes/2024/Title{n}/"


def _chapter_all_url(ch_num: int) -> str:
    """Generate Chapter All URL for given chapter number."""
    return f"https://www.flsenate.gov/Laws/Statutes/2024/Chapter{ch_num}/All"


def discover_chapters_from_title_html(html: str) -> list[int]:
    """
    Parse a Title page and return sorted chapter numbers by inspecting anchor hrefs.
    Avoid brittle heading text; rely on Chapter{N} URLs instead.
    """
    soup = BeautifulSoup(html, "lxml")
    chapters = set()
    for a in soup.select('a[href^="/Laws/Statutes/2024/Chapter"]'):
        href = a.get("href", "")
        m = CHAPTER_HREF_RE.search(href)
        if m:
            chapters.add(int(m.group(1)))
    return sorted(chapters)


def extract_sections_from_all_html(html: str) -> list[dict]:
    """
    Parse a Chapter .../All page into a list of {section, name, text}.
    Uses structured HTML parsing to extract sections from <div class="Section"> elements.
    """
    soup = BeautifulSoup(html, "lxml")
    
    sections = []
    
    # Find all section divs
    for section_div in soup.find_all('div', class_='Section'):
        section_info = {"section": "", "name": "", "text": "", "history": ""}
        
        # Extract section number from SectionNumber span
        section_num_span = section_div.find('span', class_='SectionNumber')
        if section_num_span:
            section_info["section"] = section_num_span.get_text().strip().rstrip('\u2003')
        
        # Extract section name from Catchline span
        catchline_span = section_div.find('span', class_='Catchline')
        if catchline_span:
            catchline_text_span = catchline_span.find('span', class_='CatchlineText')
            if catchline_text_span:
                section_info["name"] = catchline_text_span.get_text().strip()
        
        # Extract section body text
        section_body = section_div.find('span', class_='SectionBody')
        if section_body:
            # Get all text content from the section body, excluding history
            body_text = []
            for elem in section_body.find_all(['span', 'div']):
                if elem.get('class') and 'History' in elem.get('class'):
                    continue
                if elem.name == 'div' and elem.get('class') and 'History' in str(elem.get('class')):
                    continue
                text = elem.get_text().strip()
                if text and text not in body_text:
                    body_text.append(text)
            section_info["text"] = "\n".join(body_text)
        
        # Extract history if present
        history_div = section_div.find('div', class_='History')
        if history_div:
            history_text_span = history_div.find('span', class_='HistoryText')
            if history_text_span:
                section_info["history"] = history_text_span.get_text().strip()
        
        # Only add if we have a section number
        if section_info["section"]:
            sections.append(section_info)
    
    return sections


class CrawlSession:
    """Manages HTTP session with politeness, caching, and error handling."""
    
    def __init__(self, cache_dir: Path, delay: float = REQUEST_DELAY):
        self.cache_dir = cache_dir
        self.delay = delay
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        
        self.client = httpx.AsyncClient(
            headers={"User-Agent": USER_AGENT},
            timeout=30.0,
            follow_redirects=True
        )
        
        self.request_count = 0
        self.cache_hits = 0
        self.last_request_time = 0.0
        
    async def __aenter__(self):
        return self
        
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.client.aclose()
    
    def _cache_path(self, url: str) -> Path:
        """Generate cache file path for URL."""
        url_hash = hashlib.md5(url.encode()).hexdigest()
        domain = urlparse(url).netloc
        return self.cache_dir / f"{domain}_{url_hash}.html"
    
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=30),
        retry=retry_if_exception_type((httpx.RequestError, httpx.HTTPStatusError))
    )
    async def fetch(self, url: str, use_cache: bool = True) -> str:
        """Fetch URL content with caching and politeness."""
        cache_path = self._cache_path(url)
        
        # Check cache first
        if use_cache and cache_path.exists():
            self.cache_hits += 1
            return cache_path.read_text(encoding='utf-8')
        
        # Implement politeness delay
        current_time = asyncio.get_event_loop().time()
        time_since_last = current_time - self.last_request_time
        if time_since_last < self.delay:
            await asyncio.sleep(self.delay - time_since_last)
        
        console.print(f"[blue]Fetching:[/blue] {url}")
        response = await self.client.get(url)
        response.raise_for_status()
        
        self.request_count += 1
        self.last_request_time = asyncio.get_event_loop().time()
        
        content = response.text
        
        # Cache the content
        if use_cache:
            cache_path.write_text(content, encoding='utf-8')
        
        return content


class StatutesCrawler:
    """Main crawler for Florida Statutes."""
    
    def __init__(self, session: CrawlSession):
        self.session = session
        self.scraped_sections: Set[str] = set()
        
    async def discover_titles(self) -> List[Tuple[str, str, str]]:
        """Discover all titles from the main index page.
        
        Returns:
            List of (title_roman, title_name, title_url) tuples
        """
        console.print("[bold green]Discovering titles...[/bold green]")
        
        content = await self.session.fetch(BASE_URL)
        soup = BeautifulSoup(content, 'lxml')
        
        titles = []
        
        # Look for title links - they typically follow pattern /Laws/Statutes/2024/TitleX
        for link in soup.find_all('a', href=re.compile(r'/Laws/Statutes/2024/Title\d+')):
            href = link.get('href')
            title_match = re.search(r'Title(\d+)', href)
            if not title_match:
                continue
                
            title_num = int(title_match.group(1))
            title_roman = ROMAN_NUMERALS.get(title_num, str(title_num))
            
            # Extract title name from link text or parent elements
            title_name = link.get_text(strip=True)
            if not title_name or title_name.upper() in ['TITLE', 'CLICK HERE']:
                # Look for title name in parent elements
                parent = link.find_parent(['td', 'div', 'li'])
                if parent:
                    title_name = parent.get_text(strip=True)
                    # Clean up common patterns
                    title_name = re.sub(rf'^TITLE\s*{title_roman}\s*', '', title_name, flags=re.IGNORECASE)
            
            title_url = urljoin(BASE_URL, href)
            titles.append((title_roman, title_name, title_url))
        
        # If the above approach doesn't work, try alternative patterns
        if not titles:
            # Look for any links containing title references
            for element in soup.find_all(string=re.compile(r'TITLE\s+[IVXL]+', re.IGNORECASE)):
                parent = element.find_parent('a')
                if parent and parent.get('href'):
                    href = parent.get('href')
                    if 'Title' in href:
                        title_match = re.search(r'Title(\d+)', href)
                        if title_match:
                            title_num = int(title_match.group(1))
                            title_roman = ROMAN_NUMERALS.get(title_num, str(title_num))
                            title_name = element.strip()
                            title_name = re.sub(rf'^TITLE\s*{title_roman}\s*', '', title_name, flags=re.IGNORECASE)
                            title_url = urljoin(BASE_URL, href)
                            titles.append((title_roman, title_name, title_url))
        
        console.print(f"[green]Found {len(titles)} titles[/green]")
        return sorted(titles, key=lambda x: list(ROMAN_NUMERALS.values()).index(x[0]) if x[0] in ROMAN_NUMERALS.values() else 999)
    
    async def discover_chapters(self, title_url: str) -> List[Tuple[int, str, str]]:
        """Discover chapters within a title.
        
        Returns:
            List of (chapter_num, chapter_name, chapter_url) tuples
        """
        content = await self.session.fetch(title_url)
        soup = BeautifulSoup(content, 'lxml')
        
        chapters = []
        
        # Look for chapter links - pattern varies, try multiple approaches
        patterns = [
            r'/Laws/Statutes/2024/Chapter(\d+)',
            r'/Laws/Statutes/2024/(\d+)',
            r'Chapter\s*(\d+)'
        ]
        
        for pattern in patterns:
            for link in soup.find_all('a', href=re.compile(pattern)):
                href = link.get('href')
                chapter_match = re.search(r'(\d+)', href)
                if not chapter_match:
                    continue
                
                chapter_num = int(chapter_match.group(1))
                chapter_name = link.get_text(strip=True)
                
                # Clean up chapter name
                chapter_name = re.sub(rf'^CHAPTER\s*{chapter_num}\s*[-–—]\s*', '', chapter_name, flags=re.IGNORECASE)
                chapter_name = re.sub(rf'^{chapter_num}\s*[-–—]\s*', '', chapter_name)
                
                chapter_url = urljoin(BASE_URL, href)
                chapters.append((chapter_num, chapter_name, chapter_url))
        
        # Remove duplicates while preserving order
        seen = set()
        unique_chapters = []
        for chapter in chapters:
            if chapter[0] not in seen:
                seen.add(chapter[0])
                unique_chapters.append(chapter)
        
        return sorted(unique_chapters, key=lambda x: x[0])
    
    async def scrape_chapter_sections(self, chapter_url: str, chapter_num: int) -> List[RawSection]:
        """Scrape all sections from a chapter.
        
        Args:
            chapter_url: URL to the chapter page
            chapter_num: Chapter number for building section URLs
            
        Returns:
            List of RawSection objects
        """
        # Try to get the "Entire Chapter" view first
        entire_chapter_url = f"{chapter_url}/EntireChapter"
        sections = []
        
        try:
            content = await self.session.fetch(entire_chapter_url)
            sections = await self._parse_entire_chapter(content, chapter_num)
        except (httpx.HTTPError, Exception) as e:
            console.print(f"[yellow]Entire chapter view failed for {chapter_num}, trying individual sections: {e}[/yellow]")
            # Fallback to discovering individual sections
            sections = await self._scrape_individual_sections(chapter_url, chapter_num)
        
        return sections
    
    async def _parse_entire_chapter(self, content: str, chapter_num: int) -> List[RawSection]:
        """Parse sections from an entire chapter view."""
        soup = BeautifulSoup(content, 'lxml')
        sections = []
        retrieved_at = datetime.now(timezone.utc)
        
        # Look for section headings and content
        section_pattern = re.compile(rf'^{chapter_num}\.\d+')
        
        for element in soup.find_all(['h1', 'h2', 'h3', 'h4', 'div'], string=section_pattern):
            section_text = element.get_text(strip=True)
            section_match = re.match(rf'^({chapter_num}\.\d+(?:\.\d+)*)', section_text)
            
            if not section_match:
                continue
                
            section_num = section_match.group(1)
            
            if section_num in self.scraped_sections:
                continue
                
            # Extract section name
            section_name = section_text.replace(section_num, '').strip('.-— ')
            
            # Find the section content
            content_element = element.find_next_sibling()
            section_content = ""
            history_content = ""
            
            while content_element:
                text = content_element.get_text(strip=True)
                
                # Check if we've reached the next section
                if re.match(section_pattern, text):
                    break
                    
                # Check if this is a history section
                if text.lower().startswith('history'):
                    history_content = text
                else:
                    section_content += text + "\n\n"
                
                content_element = content_element.find_next_sibling()
            
            # Build source URL
            source_url = f"{BASE_URL}/{section_num.replace('.', '')}"
            citation = f"Fla. Stat. § {section_num} (2024)"
            
            sections.append(RawSection(
                section=section_num,
                name=section_name,
                text=section_content.strip(),
                history=history_content if history_content else None,
                source_url=source_url,
                retrieved_at=retrieved_at,
                citation=citation
            ))
            
            self.scraped_sections.add(section_num)
        
        return sections
    
    async def _scrape_individual_sections(self, chapter_url: str, chapter_num: int) -> List[RawSection]:
        """Scrape sections individually if entire chapter view fails."""
        # First, discover section numbers from the chapter index
        content = await self.session.fetch(chapter_url)
        soup = BeautifulSoup(content, 'lxml')
        
        sections = []
        section_pattern = re.compile(rf'{chapter_num}\.\d+(?:\.\d+)*')
        
        # Find all section references
        section_numbers = set()
        for text_node in soup.find_all(string=section_pattern):
            matches = section_pattern.findall(str(text_node))
            section_numbers.update(matches)
        
        # Also look in links
        for link in soup.find_all('a', href=re.compile(rf'/{chapter_num}\.?\d+')):
            href_match = re.search(rf'({chapter_num}\.\d+(?:\.\d+)*)', link.get('href'))
            if href_match:
                section_numbers.add(href_match.group(1))
        
        console.print(f"[blue]Found {len(section_numbers)} sections in chapter {chapter_num}[/blue]")
        
        # Scrape each section individually
        for section_num in sorted(section_numbers):
            if section_num in self.scraped_sections:
                continue
                
            try:
                section_url = f"{BASE_URL}/{section_num.replace('.', '')}"
                section = await self._scrape_single_section(section_url, section_num)
                if section:
                    sections.append(section)
                    self.scraped_sections.add(section_num)
            except Exception as e:
                console.print(f"[red]Failed to scrape section {section_num}: {e}[/red]")
        
        return sections
    
    async def _scrape_single_section(self, section_url: str, section_num: str) -> Optional[RawSection]:
        """Scrape a single section."""
        try:
            content = await self.session.fetch(section_url)
            soup = BeautifulSoup(content, 'lxml')
            
            # Extract section title
            title_element = soup.find(['h1', 'h2', 'h3'], string=re.compile(section_num))
            section_name = ""
            if title_element:
                title_text = title_element.get_text(strip=True)
                section_name = re.sub(rf'^{re.escape(section_num)}\.?\s*[-–—]?\s*', '', title_text, flags=re.IGNORECASE)
            
            # Extract section text
            # Look for the main content area
            content_areas = soup.find_all(['div', 'section', 'article'], class_=re.compile(r'content|statute|text', re.IGNORECASE))
            
            section_text = ""
            history_text = ""
            
            for area in content_areas:
                text = area.get_text('\n', strip=True)
                if 'history' in text.lower()[:50]:
                    history_text = text
                else:
                    section_text += text + "\n\n"
            
            # If no content areas found, get all text from body
            if not section_text:
                body = soup.find('body')
                if body:
                    section_text = body.get_text('\n', strip=True)
            
            return RawSection(
                section=section_num,
                name=section_name,
                text=section_text.strip(),
                history=history_text if history_text else None,
                source_url=section_url,
                retrieved_at=datetime.now(timezone.utc),
                citation=f"Fla. Stat. § {section_num} (2024)"
            )
            
        except Exception as e:
            console.print(f"[red]Error scraping section {section_num}: {e}[/red]")
            return None


async def crawl_statutes(
    max_titles: Optional[int] = None,
    cache_dir: Path = Path("data/raw/html"),
    delay: float = REQUEST_DELAY
) -> StatutesHierarchy:
    """Crawl the complete Florida Statutes hierarchy."""
    
    console.print("[bold blue]Starting Florida Statutes Crawler[/bold blue]")
    
    async with CrawlSession(cache_dir, delay) as session:
        crawler = StatutesCrawler(session)
        
        # Discover titles
        title_info = await crawler.discover_titles()
        if max_titles:
            title_info = title_info[:max_titles]
            console.print(f"[yellow]Limited to first {max_titles} titles for testing[/yellow]")
        
        titles = []
        
        with Progress() as progress:
            title_task = progress.add_task("[green]Processing titles...", total=len(title_info))
            
            for title_roman, title_name, title_url in title_info:
                console.print(f"\n[bold yellow]Processing Title {title_roman}: {title_name}[/bold yellow]")
                
                # Use new robust chapter discovery
                title_html = await session.fetch(title_url)
                chapter_nums = discover_chapters_from_title_html(title_html)
                console.print(f"[blue]Found {len(chapter_nums)} chapters in Title {title_roman}[/blue]")
                
                chapters = []
                
                for ch in chapter_nums:
                    url = _chapter_all_url(ch)  # use /All instead of /EntireChapter
                    html = await session.fetch(url)
                    secs = extract_sections_from_all_html(html)
                    console.print(f"[cyan]  Processing Chapter {ch}: scraped {len(secs)} sections[/cyan]")
                    
                    # Convert parsed sections to RawSection objects with metadata
                    sections = []
                    retrieved_at = datetime.now(timezone.utc)
                    
                    for sec in secs:
                        sections.append(RawSection(
                            section=sec["section"],
                            name=sec["name"],
                            text=sec["text"].strip(),
                            history=sec["history"] if sec["history"] else None,
                            source_url=url,
                            retrieved_at=retrieved_at,
                            citation=f"Fla. Stat. § {sec['section']} (2024)"
                        ))
                    
                    chapters.append(Chapter(
                        chapter=ch,
                        name=f"Chapter {ch}",  # Generic name since we don't parse chapter names
                        sections=sections
                    ))
                
                titles.append(Title(
                    title=title_roman,
                    name=title_name,
                    chapters=chapters
                ))
                
                progress.update(title_task, advance=1)
        
        hierarchy = StatutesHierarchy(
            edition_year=2024,
            edition_note="Including 2025C",
            retrieved_at=datetime.now(timezone.utc),
            titles=titles
        )
        
        console.print(f"\n[bold green]Crawling complete![/bold green]")
        console.print(f"[green]Total requests: {session.request_count}[/green]")
        console.print(f"[green]Cache hits: {session.cache_hits}[/green]")
        console.print(f"[green]Total titles: {len(titles)}[/green]")
        console.print(f"[green]Total chapters: {sum(len(t.chapters) for t in titles)}[/green]")
        console.print(f"[green]Total sections: {sum(len(c.sections) for t in titles for c in t.chapters)}[/green]")
        
        return hierarchy


@app.command()
def main(
    out: Path = typer.Option("data/json/fl_statutes_hierarchy.json", help="Output JSON file"),
    cache: Path = typer.Option("data/raw/html", help="HTML cache directory"),
    max_titles: Optional[int] = typer.Option(None, help="Limit number of titles (for testing)"),
    delay: float = typer.Option(REQUEST_DELAY, help="Delay between requests in seconds"),
    resume: bool = typer.Option(True, help="Resume from cache if available")
):
    """Crawl Florida Statutes and save hierarchy to JSON."""
    
    try:
        # Create output directory
        out.parent.mkdir(parents=True, exist_ok=True)
        
        # Run the crawler
        hierarchy = asyncio.run(crawl_statutes(max_titles, cache, delay))
        
        # Save to JSON
        with open(out, 'wb') as f:
            f.write(orjson.dumps(
                hierarchy.model_dump(mode='json'),
                option=orjson.OPT_INDENT_2
            ))
        
        console.print(f"\n[bold green]Hierarchy saved to {out}[/bold green]")
        
        # Generate quick stats
        total_chapters = sum(len(t.chapters) for t in hierarchy.titles)
        total_sections = sum(len(c.sections) for t in hierarchy.titles for c in t.chapters)
        
        console.print(f"[green]Final stats:[/green]")
        console.print(f"  Titles: {len(hierarchy.titles)}")
        console.print(f"  Chapters: {total_chapters}")
        console.print(f"  Sections: {total_sections}")
        
    except KeyboardInterrupt:
        console.print("\n[yellow]Crawling interrupted by user[/yellow]")
        sys.exit(1)
    except Exception as e:
        console.print(f"\n[red]Crawling failed: {e}[/red]")
        sys.exit(1)


if __name__ == "__main__":
    app()