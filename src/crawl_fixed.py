"""
Fixed Florida Statutes crawler based on actual site structure analysis.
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
        """Discover all titles from the main index page."""
        
        console.print("[bold green]Discovering titles...[/bold green]")
        
        content = await self.session.fetch(BASE_URL)
        soup = BeautifulSoup(content, 'lxml')
        
        titles = []
        
        # Look for title links - they follow pattern /Laws/Statutes/2024/Title1/#Title1
        for link in soup.find_all('a', href=lambda x: x and '/Laws/Statutes/2024/Title' in x):
            href = link.get('href')
            
            # Extract title number from href like /Laws/Statutes/2024/Title1/#Title1
            title_match = re.search(r'/Title(\d+)/#Title\d+', href)
            if not title_match:
                continue
                
            title_num = int(title_match.group(1))
            title_roman = ROMAN_NUMERALS.get(title_num, str(title_num))
            
            # Extract title name from link text
            link_text = link.get_text(strip=True)
            
            # Parse the title text which looks like:
            # "Title I\nCONSTRUCTION OF STATUTES \n(Ch. 1-2)"
            lines = [line.strip() for line in link_text.split('\n') if line.strip()]
            
            title_name = "UNKNOWN"
            if len(lines) >= 2:
                # Second line is usually the title name
                title_name = lines[1]
                # Remove chapter info if present
                if lines[-1].startswith('(Ch.'):
                    # Title name might be everything except the last line
                    title_name = ' '.join(lines[1:-1])
            
            title_url = f"https://www.flsenate.gov{href}"
            titles.append((title_roman, title_name, title_url))
        
        console.print(f"[green]Found {len(titles)} titles[/green]")
        return sorted(titles, key=lambda x: list(ROMAN_NUMERALS.values()).index(x[0]) if x[0] in ROMAN_NUMERALS.values() else 999)
    
    async def discover_chapters(self, title_url: str) -> List[Tuple[int, str, str]]:
        """Discover chapters within a title."""
        
        content = await self.session.fetch(title_url)
        soup = BeautifulSoup(content, 'lxml')
        
        chapters = []
        
        # Look for chapter links - pattern: /Laws/Statutes/2024/Chapter{number}
        for link in soup.find_all('a', href=lambda x: x and '/Laws/Statutes/2024/Chapter' in x):
            href = link.get('href')
            chapter_match = re.search(r'/Chapter(\d+)', href)
            if not chapter_match:
                continue
            
            chapter_num = int(chapter_match.group(1))
            
            # Extract chapter name from link text
            link_text = link.get_text(strip=True)
            
            # Parse chapter text which looks like:
            # "Chapter 1\n- DEFINITIONS"
            lines = [line.strip() for line in link_text.split('\n') if line.strip()]
            
            chapter_name = "UNKNOWN"
            if len(lines) >= 2:
                # Look for the line starting with dash
                for line in lines[1:]:
                    if line.startswith('-'):
                        chapter_name = line[1:].strip()
                        break
            
            chapter_url = f"https://www.flsenate.gov{href}"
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
        """Scrape all sections from a chapter by discovering individual sections."""
        
        # Get the chapter page to discover sections
        content = await self.session.fetch(chapter_url)
        soup = BeautifulSoup(content, 'lxml')
        
        # Find section references in the page
        section_numbers = set()
        
        # Look for section patterns in text and links
        section_pattern = rf'{chapter_num}\.\d+(?:\.\d+)*'
        
        # Search in all text content
        for text_element in soup.find_all(text=True):
            matches = re.findall(section_pattern, text_element)
            section_numbers.update(matches)
        
        # Search in href attributes
        for link in soup.find_all('a', href=True):
            href = link.get('href')
            matches = re.findall(section_pattern, href)
            section_numbers.update(matches)
            
            # Also check link text
            link_text = link.get_text()
            matches = re.findall(section_pattern, link_text)
            section_numbers.update(matches)
        
        # If we didn't find many sections, try some common patterns
        if len(section_numbers) < 5:
            # Try some common section numbers
            for i in range(1, 100):
                test_sections = [
                    f"{chapter_num}.{i:03d}",  # Like 97.012
                    f"{chapter_num}.{i:02d}",  # Like 97.12
                    f"{chapter_num}.{i:04d}",  # Like 97.0012
                    f"{chapter_num}.{i}",      # Like 97.1
                ]
                
                for test_section in test_sections:
                    test_url = f"{BASE_URL}/{test_section}"
                    try:
                        # Quick check if section exists
                        response = await self.session.client.head(test_url)
                        if response.status_code == 200:
                            section_numbers.add(test_section)
                    except:
                        pass  # Section doesn't exist, continue
                
                # Don't check too many if we're not finding anything
                if len(section_numbers) == 0 and i > 20:
                    break
        
        console.print(f"[blue]Found {len(section_numbers)} sections in chapter {chapter_num}[/blue]")
        
        sections = []
        
        # Scrape each section individually
        for section_num in sorted(section_numbers):
            if section_num in self.scraped_sections:
                continue
                
            try:
                section = await self._scrape_single_section(section_num)
                if section:
                    sections.append(section)
                    self.scraped_sections.add(section_num)
            except Exception as e:
                console.print(f"[red]Failed to scrape section {section_num}: {e}[/red]")
        
        return sections
    
    async def _scrape_single_section(self, section_num: str) -> Optional[RawSection]:
        """Scrape a single section."""
        
        section_url = f"{BASE_URL}/{section_num}"
        
        try:
            content = await self.session.fetch(section_url)
            soup = BeautifulSoup(content, 'lxml')
            
            # Extract section title from page title or heading
            section_name = "UNKNOWN"
            
            # Try page title first
            title_element = soup.find('title')
            if title_element:
                title_text = title_element.get_text()
                # Title format: "Chapter 97 Section 012 - 2024 Florida Statutes - The Florida Senate"
                if ' - ' in title_text:
                    section_name = title_text.split(' - ')[0].strip()
                    section_name = re.sub(r'^Chapter \d+ Section \d+ ?', '', section_name).strip()
            
            # Try to find section heading in page content
            if section_name in ["UNKNOWN", ""]:
                for heading in soup.find_all(['h1', 'h2', 'h3', 'h4']):
                    heading_text = heading.get_text(strip=True)
                    if section_num in heading_text:
                        section_name = heading_text.replace(section_num, '').strip('.- ')
                        break
            
            # Extract section content
            section_text = ""
            history_text = ""
            
            # Look for the main content
            # Try to find content areas with specific classes or IDs
            content_selectors = [
                '[class*="statute"]',
                '[class*="content"]', 
                '[class*="text"]',
                'main',
                '.main',
                '#main',
                'body'
            ]
            
            content_found = False
            for selector in content_selectors:
                content_elements = soup.select(selector)
                if content_elements:
                    for element in content_elements:
                        element_text = element.get_text('\n', strip=True)
                        
                        # Skip if this is just navigation or header
                        if len(element_text) < 100 or 'florida senate' in element_text.lower():
                            continue
                            
                        # Check if this looks like statute content
                        if section_num in element_text or any(marker in element_text.lower() for marker in ['(1)', '(a)', 'history']):
                            section_text = element_text
                            content_found = True
                            break
                    
                    if content_found:
                        break
            
            # If no specific content found, get all body text
            if not section_text:
                body = soup.find('body')
                if body:
                    section_text = body.get_text('\n', strip=True)
            
            # Split history if present
            if 'history' in section_text.lower():
                parts = re.split(r'\n\s*history[\s:]*', section_text, flags=re.IGNORECASE)
                if len(parts) > 1:
                    section_text = parts[0].strip()
                    history_text = parts[1].strip()
            
            # Clean up the section text
            section_text = self._clean_section_text(section_text, section_num)
            
            return RawSection(
                section=section_num,
                name=section_name,
                text=section_text,
                history=history_text if history_text else None,
                source_url=section_url,
                retrieved_at=datetime.now(timezone.utc),
                citation=f"Fla. Stat. § {section_num} (2024)"
            )
            
        except Exception as e:
            console.print(f"[red]Error scraping section {section_num}: {e}[/red]")
            return None
    
    def _clean_section_text(self, text: str, section_num: str) -> str:
        """Clean up section text to remove navigation and irrelevant content."""
        
        # Remove common navigation text
        clean_patterns = [
            r'2024 Florida Statutes.*?The Florida Senate',
            r'Florida Senate.*?2024',
            r'Print Email.*?Facebook.*?Twitter',
            r'Home\s+Laws & Statutes',
            r'Laws & Statutes.*?Statutes',
            r'Quick Links.*?\n',
            r'Navigation.*?\n',
            r'Footer.*?\n',
        ]
        
        for pattern in clean_patterns:
            text = re.sub(pattern, '', text, flags=re.IGNORECASE | re.DOTALL)
        
        # Remove excessive whitespace
        text = re.sub(r'\n{3,}', '\n\n', text)
        text = re.sub(r' {3,}', ' ', text)
        
        return text.strip()


async def crawl_statutes(
    max_titles: Optional[int] = None,
    cache_dir: Path = Path("data/raw/html"),
    delay: float = REQUEST_DELAY
) -> StatutesHierarchy:
    """Crawl the complete Florida Statutes hierarchy."""
    
    console.print("[bold blue]Starting Florida Statutes Crawler (Fixed Version)[/bold blue]")
    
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
                
                # Discover chapters in this title
                chapter_info = await crawler.discover_chapters(title_url)
                console.print(f"[blue]Found {len(chapter_info)} chapters in Title {title_roman}[/blue]")
                
                chapters = []
                
                for chapter_num, chapter_name, chapter_url in chapter_info:
                    console.print(f"[cyan]  Processing Chapter {chapter_num}: {chapter_name}[/cyan]")
                    
                    # Scrape sections in this chapter
                    sections = await crawler.scrape_chapter_sections(chapter_url, chapter_num)
                    console.print(f"[green]    Scraped {len(sections)} sections[/green]")
                    
                    chapters.append(Chapter(
                        chapter=chapter_num,
                        name=chapter_name,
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