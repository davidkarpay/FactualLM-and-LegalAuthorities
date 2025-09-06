#!/usr/bin/env python3
"""
Crawler for Florida Standard Criminal Jury Instructions from The Florida Bar.
"""
from __future__ import annotations
import re
import json
import httpx
import time
from pathlib import Path
from typing import List, Dict, Optional
from dataclasses import dataclass, asdict
from urllib.parse import urljoin, urlparse
from bs4 import BeautifulSoup

@dataclass
class JuryInstruction:
    """Represents a single jury instruction with all metadata."""
    instruction_id: str           # e.g., "11.13"
    chapter: int                  # e.g., 11 (Sex Offenses)
    chapter_title: str            # e.g., "Sex Offenses"
    title: str                    # e.g., "Sexual Battery"
    full_text: str                # Complete instruction text
    jury_text: List[str]          # Boldface portions (read to jury)
    judge_directions: List[str]   # Italic portions (judge guidance)
    variables: List[str]          # Bracketed customizable elements
    statutes_referenced: List[str] # Florida Statutes cited
    elements: List[str]           # Crime elements from instruction
    lesser_included: List[str]    # Category 1/2 lesser crimes
    notes: str                    # Committee notes/guidance
    last_updated: Optional[str]   # Amendment date
    source_url: str               # Original URL

class JuryInstructionsCrawler:
    """Crawls Florida Standard Criminal Jury Instructions."""
    
    def __init__(self):
        self.base_url = "https://www.floridabar.org"
        self.instructions_url = "https://www.floridabar.org/rules/florida-standard-jury-instructions/criminal-jury-instructions-home/criminal-jury-instructions/"
        self.headers = {
            "User-Agent": "FL-LegalAuthorities/1.0 (+criminal-jury-instructions)",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"
        }
        self.session = httpx.Client(timeout=30, headers=self.headers, follow_redirects=True)
        
        # Regex patterns for parsing
        self.statute_pattern = re.compile(r'\b\d{1,4}\.\d{2,4}(?:\(\d+\))?(?:\([a-z]+\))?\b')
        self.instruction_id_pattern = re.compile(r'\b\d+\.\d+(?:\.\d+)?\b')
        self.bracket_pattern = re.compile(r'\[([^\]]+)\]')
        
    def fetch_page(self, url: str) -> str:
        """Fetch a webpage with error handling."""
        try:
            response = self.session.get(url)
            response.raise_for_status()
            return response.text
        except Exception as e:
            print(f"Error fetching {url}: {e}")
            return ""
    
    def parse_main_page(self) -> List[Dict[str, str]]:
        """Parse the main instructions page to find chapter links."""
        print(f"Fetching main instructions page: {self.instructions_url}")
        html = self.fetch_page(self.instructions_url)
        
        if not html:
            return []
        
        soup = BeautifulSoup(html, 'html.parser')
        chapters = []
        
        # Look for chapter-specific links (sji-criminal-chapter-X/)
        for link in soup.find_all('a', href=True):
            href = link.get('href', '')
            text = link.get_text(strip=True)
            
            # Look for chapter URLs
            if 'sji-criminal-chapter-' in href and href.endswith('/'):
                full_url = urljoin(self.base_url, href)
                
                # Extract chapter number from URL
                chapter_match = re.search(r'chapter-(\d+)', href)
                chapter_num = int(chapter_match.group(1)) if chapter_match else 0
                
                chapters.append({
                    'title': text,
                    'url': full_url,
                    'chapter_num': chapter_num,
                    'type': 'chapter'
                })
        
        # Sort by chapter number
        chapters.sort(key=lambda x: x['chapter_num'])
        
        print(f"Found {len(chapters)} instruction chapters")
        for chapter in chapters:
            print(f"  Chapter {chapter['chapter_num']}: {chapter['title']}")
        
        return chapters
    
    def parse_instruction_content(self, html: str, source_url: str, chapter_num: int = 0) -> List[JuryInstruction]:
        """Parse HTML content from a chapter page to extract individual jury instructions."""
        soup = BeautifulSoup(html, 'html.parser')
        instructions = []
        
        # Remove script and style elements
        for script in soup(["script", "style"]):
            script.decompose()
        
        # Look for instruction blocks - they might be in specific HTML structures
        # Try to find content sections that contain instructions
        content_areas = []
        
        # Look for main content areas
        for selector in ['.entry-content', '.content', 'main', '.post-content', 'article']:
            content = soup.select(selector)
            if content:
                content_areas.extend(content)
        
        if not content_areas:
            # Fallback to body content
            content_areas = [soup]
        
        for content_area in content_areas:
            # Get text and look for instruction patterns
            text_content = content_area.get_text()
            
            # Look for instruction number patterns within the chapter
            instruction_matches = re.finditer(r'\b(\d+\.\d+(?:\.\d+)?)\s+([A-Z][^.\n]*(?:\.[^.\n]*)*)', text_content)
            
            for match in instruction_matches:
                instruction_id = match.group(1)
                title = match.group(2).strip()
                
                # Get the full instruction text (heuristic: next 1000 chars)
                start_pos = match.end()
                end_pos = min(start_pos + 2000, len(text_content))
                instruction_text = text_content[match.start():end_pos]
                
                # Only process if it looks like a real instruction number for this chapter
                if instruction_id.startswith(f"{chapter_num}.") or chapter_num == 0:
                    instruction = self._parse_single_instruction_from_match(
                        instruction_id, title, instruction_text, source_url, chapter_num
                    )
                    if instruction:
                        instructions.append(instruction)
        
        # If no structured instructions found, try simpler text parsing
        if not instructions:
            full_text = soup.get_text()
            sections = self._split_into_instructions(full_text)
            
            for section in sections:
                instruction = self._parse_single_instruction(section, source_url)
                if instruction:
                    instructions.append(instruction)
        
        return instructions
    
    def _split_into_instructions(self, text: str) -> List[str]:
        """Split full text into individual instruction sections."""
        sections = []
        
        # Split by instruction number patterns (e.g., "11.1", "11.2", etc.)
        # This is a heuristic approach - may need refinement based on actual format
        lines = text.split('\n')
        current_section = []
        
        for line in lines:
            line = line.strip()
            if not line:
                continue
            
            # Check if line starts with instruction number pattern
            if re.match(r'^\d+\.\d+(?:\.\d+)?\s+', line):
                # Save previous section if it exists
                if current_section:
                    sections.append('\n'.join(current_section))
                    current_section = []
                
                current_section.append(line)
            else:
                current_section.append(line)
        
        # Add final section
        if current_section:
            sections.append('\n'.join(current_section))
        
        return sections
    
    def _parse_single_instruction(self, text: str, source_url: str) -> Optional[JuryInstruction]:
        """Parse a single instruction section into structured data."""
        if not text.strip():
            return None
        
        lines = text.split('\n')
        first_line = lines[0].strip()
        
        # Extract instruction ID from first line
        id_match = re.match(r'^(\d+\.\d+(?:\.\d+)?)', first_line)
        if not id_match:
            return None
        
        instruction_id = id_match.group(1)
        
        # Extract chapter number
        chapter = int(instruction_id.split('.')[0])
        
        # Extract title (remainder of first line after ID)
        title = re.sub(r'^\d+\.\d+(?:\.\d+)?\s*', '', first_line).strip()
        
        # Parse formatted text elements
        jury_text = self._extract_jury_text(text)
        judge_directions = self._extract_judge_directions(text)
        variables = self._extract_variables(text)
        
        # Find statute references
        statutes = list(set(self.statute_pattern.findall(text)))
        
        # Extract elements (heuristic - look for numbered lists)
        elements = self._extract_elements(text)
        
        # Look for notes section
        notes = self._extract_notes(text)
        
        return JuryInstruction(
            instruction_id=instruction_id,
            chapter=chapter,
            chapter_title=self._get_chapter_title(chapter),
            title=title,
            full_text=text,
            jury_text=jury_text,
            judge_directions=judge_directions,
            variables=variables,
            statutes_referenced=statutes,
            elements=elements,
            lesser_included=[],  # Will be populated separately
            notes=notes,
            last_updated=None,  # Will be extracted if found
            source_url=source_url
        )
    
    def _extract_jury_text(self, text: str) -> List[str]:
        """Extract text that should be read to jury (typically in bold)."""
        # This is a heuristic - in HTML, look for <b> or <strong> tags
        # In plain text, may need different approach
        jury_passages = []
        
        # Look for patterns that indicate jury instructions
        # Common patterns: quotes, "The defendant is charged with..."
        sentences = re.split(r'[.!?]+', text)
        for sentence in sentences:
            sentence = sentence.strip()
            if any(phrase in sentence.lower() for phrase in [
                'the defendant is charged',
                'to prove the crime',
                'the state must prove',
                'you must find'
            ]):
                jury_passages.append(sentence)
        
        return jury_passages
    
    def _extract_judge_directions(self, text: str) -> List[str]:
        """Extract directions for the judge (typically in italics)."""
        directions = []
        
        # Look for parenthetical directions
        parenthetical = re.findall(r'\([^)]+\)', text)
        directions.extend(parenthetical)
        
        return directions
    
    def _extract_variables(self, text: str) -> List[str]:
        """Extract variable placeholders in brackets."""
        return self.bracket_pattern.findall(text)
    
    def _extract_elements(self, text: str) -> List[str]:
        """Extract crime elements from instruction."""
        elements = []
        
        # Look for numbered lists or "element" mentions
        lines = text.split('\n')
        for line in lines:
            line = line.strip()
            if re.match(r'^\d+\.\s', line) or 'element' in line.lower():
                elements.append(line)
        
        return elements
    
    def _extract_notes(self, text: str) -> str:
        """Extract committee notes or additional guidance."""
        # Look for "Note:" or "Comment:" sections
        note_match = re.search(r'(Note:|Comment:|Source:)(.+?)(?=\n\n|\Z)', text, re.IGNORECASE | re.DOTALL)
        if note_match:
            return note_match.group(2).strip()
        return ""
    
    def _parse_single_instruction_from_match(self, instruction_id: str, title: str, 
                                           instruction_text: str, source_url: str, 
                                           chapter_num: int) -> Optional[JuryInstruction]:
        """Parse a single instruction from a regex match into structured data."""
        if not instruction_text.strip():
            return None
        
        # Extract chapter number from instruction_id if not provided
        if chapter_num == 0:
            chapter_num = int(instruction_id.split('.')[0])
        
        # Parse formatted text elements
        jury_text = self._extract_jury_text(instruction_text)
        judge_directions = self._extract_judge_directions(instruction_text)
        variables = self._extract_variables(instruction_text)
        
        # Find statute references
        statutes = list(set(self.statute_pattern.findall(instruction_text)))
        
        # Extract elements (heuristic - look for numbered lists)
        elements = self._extract_elements(instruction_text)
        
        # Look for notes section
        notes = self._extract_notes(instruction_text)
        
        return JuryInstruction(
            instruction_id=instruction_id,
            chapter=chapter_num,
            chapter_title=self._get_chapter_title(chapter_num),
            title=title,
            full_text=instruction_text,
            jury_text=jury_text,
            judge_directions=judge_directions,
            variables=variables,
            statutes_referenced=statutes,
            elements=elements,
            lesser_included=[],  # Will be populated separately
            notes=notes,
            last_updated=None,  # Will be extracted if found
            source_url=source_url
        )
    
    def _get_chapter_title(self, chapter_num: int) -> str:
        """Map chapter numbers to titles."""
        chapter_titles = {
            1: "Preliminary Instructions",
            2: "General Instructions",
            3: "Final Instructions", 
            4: "Special Situations",
            5: "Inchoate Crimes",
            6: "Homicide",
            7: "Assault and Battery",
            8: "Kidnapping and False Imprisonment",
            9: "Sex Offenses",
            10: "Robbery",
            11: "Burglary and Criminal Mischief",
            12: "Theft and Related Crimes",
            13: "Forgery and Counterfeiting",
            14: "Drug Offenses",
            15: "Weapons and Firearms",
            16: "Public Order",
            17: "Traffic Offenses",
            18: "Domestic Violence",
            19: "Computer Crimes",
            20: "Environmental Crimes",
            # Add more as needed
        }
        return chapter_titles.get(chapter_num, f"Chapter {chapter_num}")
    
    def crawl_all_instructions(self) -> List[JuryInstruction]:
        """Main method to crawl all jury instructions."""
        print("Starting Florida Criminal Jury Instructions crawl...")
        
        # Get instruction sources from main page
        sources = self.parse_main_page()
        
        if not sources:
            print("No instruction sources found")
            return []
        
        all_instructions = []
        
        for source in sources:
            print(f"Processing: {source['title']}")
            time.sleep(1)  # Be polite to server
            
            html = self.fetch_page(source['url'])
            if html:
                instructions = self.parse_instruction_content(html, source['url'])
                all_instructions.extend(instructions)
                print(f"Extracted {len(instructions)} instructions from {source['title']}")
        
        print(f"Total instructions crawled: {len(all_instructions)}")
        return all_instructions
    
    def save_instructions(self, instructions: List[JuryInstruction], output_file: str):
        """Save instructions to JSON file."""
        output_path = Path(output_file)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        # Convert to JSON-serializable format
        data = [asdict(instruction) for instruction in instructions]
        
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        
        print(f"Saved {len(instructions)} instructions to {output_path}")
    
    def close(self):
        """Clean up resources."""
        self.session.close()

def main():
    """Main execution function."""
    crawler = JuryInstructionsCrawler()
    
    try:
        # Crawl all instructions
        instructions = crawler.crawl_all_instructions()
        
        if instructions:
            # Save to output file
            output_file = "data/jury_instructions/criminal_instructions.json"
            crawler.save_instructions(instructions, output_file)
            
            # Print summary
            chapters = set(inst.chapter for inst in instructions)
            print(f"\nSummary:")
            print(f"  Total instructions: {len(instructions)}")
            print(f"  Chapters covered: {len(chapters)} ({sorted(chapters)})")
            print(f"  Average elements per instruction: {sum(len(inst.elements) for inst in instructions) / len(instructions):.1f}")
            print(f"  Total statute references: {sum(len(inst.statutes_referenced) for inst in instructions)}")
        
    except Exception as e:
        print(f"Error during crawling: {e}")
        raise
    finally:
        crawler.close()

if __name__ == "__main__":
    main()