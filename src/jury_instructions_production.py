#!/usr/bin/env python3
"""
Production jury instructions crawler for Florida Standard Criminal Jury Instructions.
Uses built-in urllib to avoid external dependencies.
"""
from __future__ import annotations
import re
import json
import time
import urllib.request
import urllib.error
from pathlib import Path
from typing import List, Dict, Optional
from dataclasses import dataclass, asdict
from urllib.parse import urljoin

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
        
        # Regex patterns for parsing
        self.statute_pattern = re.compile(r'\b\d{1,4}\.\d{2,4}(?:\(\d+\))?(?:\([a-z]+\))?\b')
        self.instruction_id_pattern = re.compile(r'\b\d+\.\d+(?:\.\d+)?\b')
        self.bracket_pattern = re.compile(r'\[([^\]]+)\]')
        
    def fetch_page(self, url: str) -> str:
        """Fetch a webpage with error handling."""
        try:
            req = urllib.request.Request(url, headers=self.headers)
            with urllib.request.urlopen(req, timeout=30) as response:
                return response.read().decode('utf-8', errors='ignore')
        except Exception as e:
            print(f"Error fetching {url}: {e}")
            return ""
    
    def parse_main_page(self) -> List[Dict[str, str]]:
        """Parse the main instructions page to find chapter links."""
        print(f"Fetching main instructions page: {self.instructions_url}")
        html = self.fetch_page(self.instructions_url)
        
        if not html:
            return []
        
        chapters = []
        
        # Look for chapter-specific links (sji-criminal-chapter-X/)
        chapter_links = re.findall(r'href="([^"]*sji-criminal-chapter-(\d+)[^"]*)"', html)
        
        for href, chapter_num_str in chapter_links:
            full_url = urljoin(self.base_url, href)
            chapter_num = int(chapter_num_str)
            
            # Get chapter title from mapping
            chapter_title = self._get_chapter_title(chapter_num)
            
            chapters.append({
                'title': chapter_title,
                'url': full_url,
                'chapter_num': chapter_num,
                'type': 'chapter'
            })
        
        # Remove duplicates and sort by chapter number
        seen_chapters = set()
        unique_chapters = []
        for chapter in chapters:
            if chapter['chapter_num'] not in seen_chapters:
                unique_chapters.append(chapter)
                seen_chapters.add(chapter['chapter_num'])
        
        unique_chapters.sort(key=lambda x: x['chapter_num'])
        
        print(f"Found {len(unique_chapters)} instruction chapters")
        for chapter in unique_chapters:
            print(f"  Chapter {chapter['chapter_num']}: {chapter['title']}")
        
        return unique_chapters
    
    def parse_instruction_content(self, html: str, source_url: str, chapter_num: int = 0) -> List[JuryInstruction]:
        """Parse HTML content from a chapter page to extract individual jury instructions."""
        instructions = []
        
        # Remove HTML tags but preserve structure
        text_content = re.sub(r'<[^>]+>', ' ', html)
        text_content = re.sub(r'\s+', ' ', text_content).strip()
        
        # Look for instruction patterns within the chapter
        instruction_pattern = rf'\b({chapter_num}\.\d+(?:\.\d+)?)\s+([A-Z][A-Za-z\s,\-:()]+?)(?=\s+{chapter_num}\.\d+|\s+\d+\.\d+|$)'
        instruction_matches = re.finditer(instruction_pattern, text_content)
        
        for match in instruction_matches:
            instruction_id = match.group(1)
            title = match.group(2).strip()
            
            # Basic validation - title should be reasonable
            if len(title) < 5 or len(title) > 150:
                continue
            if re.search(r'\d{4}', title):  # Avoid dates/years in titles
                continue
                
            # Get instruction content (heuristic: next 2000 chars after match)
            start_pos = match.start()
            end_pos = min(len(text_content), match.end() + 2000)
            instruction_text = text_content[start_pos:end_pos]
            
            instruction = self._parse_single_instruction_from_match(
                instruction_id, title, instruction_text, source_url, chapter_num
            )
            if instruction:
                instructions.append(instruction)
        
        return instructions
    
    def _parse_single_instruction_from_match(self, instruction_id: str, title: str, 
                                           instruction_text: str, source_url: str, 
                                           chapter_num: int) -> Optional[JuryInstruction]:
        """Parse a single instruction from a regex match into structured data."""
        if not instruction_text.strip():
            return None
        
        # Extract chapter number from instruction_id if not provided
        if chapter_num == 0:
            try:
                chapter_num = int(instruction_id.split('.')[0])
            except:
                chapter_num = 0
        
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
    
    def _extract_jury_text(self, text: str) -> List[str]:
        """Extract text that should be read to jury (typically in bold)."""
        jury_passages = []
        
        # Look for patterns that indicate jury instructions
        sentences = re.split(r'[.!?]+', text)
        for sentence in sentences:
            sentence = sentence.strip()
            if any(phrase in sentence.lower() for phrase in [
                'the defendant is charged',
                'to prove the crime',
                'the state must prove',
                'you must find',
                'if you find',
                'the elements'
            ]):
                if len(sentence) > 10:  # Avoid very short fragments
                    jury_passages.append(sentence)
        
        return jury_passages
    
    def _extract_judge_directions(self, text: str) -> List[str]:
        """Extract directions for the judge (typically in italics)."""
        directions = []
        
        # Look for parenthetical directions
        parenthetical = re.findall(r'\([^)]{10,}\)', text)
        directions.extend(parenthetical)
        
        # Look for instruction-specific guidance
        if 'give only if' in text.lower() or 'use only when' in text.lower():
            guidance_match = re.search(r'(give only if|use only when)[^.]*\.', text, re.IGNORECASE)
            if guidance_match:
                directions.append(guidance_match.group(0))
        
        return directions
    
    def _extract_variables(self, text: str) -> List[str]:
        """Extract variable placeholders in brackets."""
        variables = self.bracket_pattern.findall(text)
        # Filter out HTML artifacts and very short variables
        filtered_vars = [v for v in variables if len(v) > 1 and not re.match(r'^[0-9\s]*$', v)]
        return filtered_vars
    
    def _extract_elements(self, text: str) -> List[str]:
        """Extract crime elements from instruction."""
        elements = []
        
        # Look for numbered elements
        element_pattern = r'(\d+)\.\s+([^.]{20,}\.)'
        element_matches = re.findall(element_pattern, text)
        for num, element_text in element_matches:
            elements.append(f"{num}. {element_text.strip()}")
        
        # Look for "element" mentions
        lines = text.split('.')
        for line in lines:
            line = line.strip()
            if 'element' in line.lower() and 20 <= len(line) <= 200:
                elements.append(line)
        
        return elements
    
    def _extract_notes(self, text: str) -> str:
        """Extract committee notes or additional guidance."""
        # Look for "Note:" or "Comment:" sections
        note_patterns = [
            r'(Note:|Comment:|Source:|Committee Note:)(.+?)(?=Note:|Comment:|Source:|Committee Note:|\Z)',
            r'(Effective|Amended|History:)([^.]*\.)'
        ]
        
        for pattern in note_patterns:
            note_match = re.search(pattern, text, re.IGNORECASE | re.DOTALL)
            if note_match:
                return note_match.group(2).strip()
        
        return ""
    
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
        }
        return chapter_titles.get(chapter_num, f"Chapter {chapter_num}")
    
    def crawl_all_instructions(self, max_chapters: int = None) -> List[JuryInstruction]:
        """Main method to crawl all jury instructions."""
        print("Starting Florida Criminal Jury Instructions crawl...")
        
        # Get instruction sources from main page
        sources = self.parse_main_page()
        
        if not sources:
            print("No instruction sources found")
            return []
        
        if max_chapters:
            sources = sources[:max_chapters]
            print(f"Limiting to first {max_chapters} chapters")
        
        all_instructions = []
        
        for i, source in enumerate(sources, 1):
            print(f"\nProcessing {i}/{len(sources)}: {source['title']} (Chapter {source['chapter_num']})")
            time.sleep(1)  # Be polite to server
            
            html = self.fetch_page(source['url'])
            if html:
                instructions = self.parse_instruction_content(
                    html, source['url'], source['chapter_num']
                )
                all_instructions.extend(instructions)
                print(f"  Extracted {len(instructions)} instructions")
        
        print(f"\nTotal instructions crawled: {len(all_instructions)}")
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

def main():
    """Main execution function."""
    import argparse
    
    parser = argparse.ArgumentParser(description='Crawl Florida Criminal Jury Instructions')
    parser.add_argument('--max-chapters', type=int, help='Maximum number of chapters to process')
    parser.add_argument('--output', default='data/jury_instructions/criminal_instructions.json', 
                       help='Output JSON file path')
    
    args = parser.parse_args()
    
    crawler = JuryInstructionsCrawler()
    
    try:
        # Crawl instructions
        instructions = crawler.crawl_all_instructions(max_chapters=args.max_chapters)
        
        if instructions:
            # Save to output file
            crawler.save_instructions(instructions, args.output)
            
            # Print summary
            chapters = set(inst.chapter for inst in instructions)
            statute_refs = sum(len(inst.statutes_referenced) for inst in instructions)
            
            print(f"\n=== CRAWL SUMMARY ===")
            print(f"Total instructions: {len(instructions)}")
            print(f"Chapters covered: {len(chapters)} ({sorted(chapters)})")
            print(f"Total statute references: {statute_refs}")
            print(f"Average statutes per instruction: {statute_refs/len(instructions):.1f}")
            
            # Show sample instructions
            print(f"\nSample instructions:")
            for inst in instructions[:3]:
                print(f"  {inst.instruction_id}: {inst.title}")
                if inst.statutes_referenced:
                    print(f"    Statutes: {', '.join(inst.statutes_referenced[:3])}")
        
    except Exception as e:
        print(f"Error during crawling: {e}")
        raise

if __name__ == "__main__":
    main()