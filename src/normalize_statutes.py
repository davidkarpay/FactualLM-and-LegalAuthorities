"""
Text normalization for Florida Statutes - converts raw section text into nested structures.

Parses subsection markers like (1), (a), (i) and dot forms 1., a., i. into a hierarchical tree
while preserving order and paragraph breaks.
"""

import re
import sys
from pathlib import Path
from typing import List, Optional, Tuple, Dict, Any

import orjson
import typer
from rich.console import Console

from schema import (
    StatutesHierarchy, Title, Chapter, RawSection, NormalizedSection,
    SectionText, SubSection
)

console = Console()
app = typer.Typer()


class SectionNormalizer:
    """Normalizes raw statute text into nested subsection structures."""
    
    # Regex patterns for different subsection markers
    PATTERNS = {
        # Primary level: (1), (2), etc. 
        'paren_num': re.compile(r'^\s*\((\d+)\)\s*(.*)$', re.MULTILINE | re.DOTALL),
        # Secondary level: (a), (b), etc.
        'paren_alpha': re.compile(r'^\s*\(([a-z])\)\s*(.*)$', re.MULTILINE | re.DOTALL),
        # Tertiary level: (i), (ii), etc.
        'paren_roman': re.compile(r'^\s*\(([ivxlcdm]+)\)\s*(.*)$', re.MULTILINE | re.DOTALL),
        
        # Dot forms: 1., 2., etc.
        'dot_num': re.compile(r'^\s*(\d+)\.\s+(.*)$', re.MULTILINE | re.DOTALL),
        # Dot forms: a., b., etc.
        'dot_alpha': re.compile(r'^\s*([a-z])\.\s+(.*)$', re.MULTILINE | re.DOTALL),
        # Dot forms: i., ii., etc.  
        'dot_roman': re.compile(r'^\s*([ivxlcdm]+)\.\s+(.*)$', re.MULTILINE | re.DOTALL),
    }
    
    # Roman numeral conversion
    ROMAN_TO_INT = {
        'i': 1, 'ii': 2, 'iii': 3, 'iv': 4, 'v': 5, 'vi': 6, 'vii': 7, 'viii': 8, 'ix': 9, 'x': 10,
        'xi': 11, 'xii': 12, 'xiii': 13, 'xiv': 14, 'xv': 15, 'xvi': 16, 'xvii': 17, 'xviii': 18,
        'xix': 19, 'xx': 20
    }
    
    def __init__(self):
        self.debug = False
        
    def normalize_section(self, raw_section: RawSection) -> NormalizedSection:
        """Convert a raw section into normalized form with nested structure."""
        
        if not raw_section.text or not raw_section.text.strip():
            # Empty section
            empty_text = SectionText(subsections=[
                SubSection(label="0", text="", subsections=[])
            ])
            
            return NormalizedSection(
                section=raw_section.section,
                name=raw_section.name,
                text=empty_text,
                history=raw_section.history,
                source_url=raw_section.source_url,
                retrieved_at=raw_section.retrieved_at,
                citation=raw_section.citation
            )
        
        # Parse the text into nested subsections
        subsections = self._parse_text(raw_section.text)
        
        # If no subsections were found, treat the entire text as one subsection
        if not subsections:
            subsections = [SubSection(
                label="0",
                text=raw_section.text.strip(),
                subsections=[]
            )]
        
        normalized_text = SectionText(subsections=subsections)
        
        return NormalizedSection(
            section=raw_section.section,
            name=raw_section.name,
            text=normalized_text,
            history=raw_section.history,
            source_url=raw_section.source_url,
            retrieved_at=raw_section.retrieved_at,
            citation=raw_section.citation
        )
    
    def _parse_text(self, text: str) -> List[SubSection]:
        """Parse text into hierarchical subsections."""
        
        # Clean up the text
        text = self._clean_text(text)
        
        if not text.strip():
            return []
        
        # Try to split into subsections using various patterns
        subsections = self._split_by_markers(text)
        
        if self.debug:
            console.print(f"[blue]Parsed {len(subsections)} top-level subsections[/blue]")
        
        return subsections
    
    def _clean_text(self, text: str) -> str:
        """Clean and normalize text formatting."""
        
        # Normalize line breaks and whitespace
        text = re.sub(r'\r\n', '\n', text)
        text = re.sub(r'\r', '\n', text)
        
        # Remove excessive whitespace while preserving paragraph breaks
        lines = []
        for line in text.split('\n'):
            cleaned_line = re.sub(r'\s+', ' ', line.strip())
            lines.append(cleaned_line)
        
        # Join lines, preserving paragraph breaks (double newlines)
        text = '\n'.join(lines)
        text = re.sub(r'\n{3,}', '\n\n', text)  # Max 2 consecutive newlines
        
        return text
    
    def _split_by_markers(self, text: str) -> List[SubSection]:
        """Split text by subsection markers into hierarchical structure."""
        
        # First, try to find top-level markers (numbers)
        sections = self._find_sections_by_pattern(text, ['paren_num', 'dot_num'])
        
        if sections:
            result = []
            for label, section_text in sections:
                # Recursively parse subsections within this section
                subsections = self._parse_subsections(section_text, level=1)
                result.append(SubSection(
                    label=label,
                    text=self._extract_direct_text(section_text, level=1),
                    subsections=subsections
                ))
            return result
        
        # If no numbered sections, try alphabetical
        sections = self._find_sections_by_pattern(text, ['paren_alpha', 'dot_alpha'])
        if sections:
            result = []
            for label, section_text in sections:
                subsections = self._parse_subsections(section_text, level=2)
                result.append(SubSection(
                    label=label,
                    text=self._extract_direct_text(section_text, level=2),
                    subsections=subsections
                ))
            return result
        
        # If no clear markers, return empty list (will be treated as single section)
        return []
    
    def _find_sections_by_pattern(self, text: str, pattern_names: List[str]) -> List[Tuple[str, str]]:
        """Find sections using specific patterns."""
        
        for pattern_name in pattern_names:
            pattern = self.PATTERNS[pattern_name]
            sections = []
            
            # Find all matches with their positions
            matches = []
            for match in pattern.finditer(text):
                label = match.group(1)
                start_pos = match.start()
                matches.append((label, start_pos, match))
            
            if len(matches) < 2:  # Need at least 2 sections to be worth splitting
                continue
            
            # Extract text between matches
            for i, (label, start_pos, match) in enumerate(matches):
                if i + 1 < len(matches):
                    next_start = matches[i + 1][1]
                    section_text = text[start_pos:next_start].strip()
                else:
                    section_text = text[start_pos:].strip()
                
                # Remove the marker from the beginning
                section_text = pattern.sub(r'\2', section_text, count=1).strip()
                sections.append((label, section_text))
            
            if sections:
                return sections
        
        return []
    
    def _parse_subsections(self, text: str, level: int) -> List[SubSection]:
        """Parse subsections at a specific nesting level."""
        
        if level == 1:
            # Look for (a), (b) or a., b. patterns
            patterns = ['paren_alpha', 'dot_alpha']
        elif level == 2:
            # Look for (i), (ii) or i., ii. patterns  
            patterns = ['paren_roman', 'dot_roman']
        else:
            # Max depth reached
            return []
        
        sections = self._find_sections_by_pattern(text, patterns)
        if not sections:
            return []
        
        result = []
        for label, section_text in sections:
            # Recursively parse deeper levels
            subsections = self._parse_subsections(section_text, level + 1)
            
            # Extract direct text (text that belongs to this level, not sub-levels)
            direct_text = self._extract_direct_text(section_text, level + 1)
            
            result.append(SubSection(
                label=label,
                text=direct_text,
                subsections=subsections
            ))
        
        return result
    
    def _extract_direct_text(self, text: str, next_level: int) -> str:
        """Extract text that belongs directly to current level, excluding sub-levels."""
        
        if next_level == 1:
            patterns = ['paren_num', 'dot_num']
        elif next_level == 2:
            patterns = ['paren_alpha', 'dot_alpha']  
        elif next_level == 3:
            patterns = ['paren_roman', 'dot_roman']
        else:
            # No deeper levels, return all text
            return text.strip()
        
        # Find the first occurrence of next-level marker
        first_marker_pos = len(text)
        
        for pattern_name in patterns:
            pattern = self.PATTERNS[pattern_name]
            match = pattern.search(text)
            if match:
                first_marker_pos = min(first_marker_pos, match.start())
        
        # Return text up to the first sub-marker
        direct_text = text[:first_marker_pos].strip()
        return direct_text
    
    def validate_structure(self, subsection: SubSection, path: str = "", level: int = 0) -> List[str]:
        """Validate the structure of a subsection tree."""
        
        issues = []
        
        # Check label format
        if level == 0:
            if not subsection.label.isdigit() and subsection.label != "0":
                issues.append(f"{path}: Invalid top-level label '{subsection.label}' (should be numeric)")
        elif level == 1:
            if len(subsection.label) != 1 or not subsection.label.isalpha():
                issues.append(f"{path}: Invalid second-level label '{subsection.label}' (should be single letter)")
        elif level == 2:
            if subsection.label not in self.ROMAN_TO_INT:
                issues.append(f"{path}: Invalid third-level label '{subsection.label}' (should be roman numeral)")
        
        # Check for empty text at leaf nodes
        if not subsection.subsections and not subsection.text.strip():
            issues.append(f"{path}: Empty leaf node")
        
        # Check ordering of siblings at same level
        current_path = f"{path}({subsection.label})" if path else f"({subsection.label})"
        
        # Recursively validate subsections
        for i, sub in enumerate(subsection.subsections):
            sub_issues = self.validate_structure(sub, current_path, level + 1)
            issues.extend(sub_issues)
            
            # Check ordering with previous sibling
            if i > 0:
                prev_sub = subsection.subsections[i - 1]
                if not self._is_properly_ordered(prev_sub.label, sub.label, level + 1):
                    issues.append(f"{current_path}: Subsection '{sub.label}' out of order after '{prev_sub.label}'")
        
        return issues
    
    def _is_properly_ordered(self, label1: str, label2: str, level: int) -> bool:
        """Check if two labels are in proper order for their level."""
        
        if level == 0:  # Numeric
            try:
                return int(label1) < int(label2)
            except ValueError:
                return label1 < label2
        elif level == 1:  # Alphabetic
            return label1 < label2
        elif level == 2:  # Roman numerals
            val1 = self.ROMAN_TO_INT.get(label1, 0)
            val2 = self.ROMAN_TO_INT.get(label2, 0)
            return val1 < val2
        
        return True


def normalize_hierarchy(hierarchy: StatutesHierarchy, debug: bool = False) -> StatutesHierarchy:
    """Normalize all sections in a statutes hierarchy."""
    
    console.print("[bold blue]Normalizing statute text structures...[/bold blue]")
    
    normalizer = SectionNormalizer()
    normalizer.debug = debug
    
    normalized_titles = []
    total_sections = 0
    normalized_count = 0
    
    for title in hierarchy.titles:
        console.print(f"[yellow]Processing Title {title.title}: {title.name}[/yellow]")
        
        normalized_chapters = []
        
        for chapter in title.chapters:
            console.print(f"[cyan]  Chapter {chapter.chapter}: {chapter.name} ({len(chapter.sections)} sections)[/cyan]")
            
            normalized_sections = []
            
            for raw_section in chapter.sections:
                total_sections += 1
                
                if isinstance(raw_section, RawSection):
                    normalized_section = normalizer.normalize_section(raw_section)
                    normalized_sections.append(normalized_section)
                    normalized_count += 1
                else:
                    # Already normalized
                    normalized_sections.append(raw_section)
            
            normalized_chapters.append(Chapter(
                chapter=chapter.chapter,
                name=chapter.name,
                parts=chapter.parts,  # Copy parts as-is
                sections=normalized_sections
            ))
        
        normalized_titles.append(Title(
            title=title.title,
            name=title.name,
            chapters=normalized_chapters
        ))
    
    console.print(f"[green]Normalization complete: {normalized_count}/{total_sections} sections processed[/green]")
    
    return StatutesHierarchy(
        edition_year=hierarchy.edition_year,
        edition_note=hierarchy.edition_note,
        retrieved_at=hierarchy.retrieved_at,
        titles=normalized_titles
    )


@app.command()
def main(
    input_file: Path = typer.Argument(..., help="Input JSON file with raw hierarchy"),
    output_file: Path = typer.Argument(..., help="Output JSON file for normalized hierarchy"),
    debug: bool = typer.Option(False, help="Enable debug output"),
    validate: bool = typer.Option(True, help="Validate normalized structure")
):
    """Normalize raw statute text into nested subsection structures."""
    
    try:
        # Load input hierarchy
        console.print(f"[blue]Loading hierarchy from {input_file}[/blue]")
        
        with open(input_file, 'rb') as f:
            data = orjson.loads(f.read())
        
        hierarchy = StatutesHierarchy(**data)
        console.print(f"[green]Loaded {len(hierarchy.titles)} titles[/green]")
        
        # Normalize the hierarchy
        normalized_hierarchy = normalize_hierarchy(hierarchy, debug=debug)
        
        # Validate structure if requested
        if validate:
            console.print("[blue]Validating normalized structure...[/blue]")
            
            normalizer = SectionNormalizer()
            total_issues = 0
            
            for title in normalized_hierarchy.titles:
                for chapter in title.chapters:
                    for section in chapter.sections:
                        if isinstance(section, NormalizedSection):
                            for subsection in section.text.subsections:
                                issues = normalizer.validate_structure(subsection)
                                if issues:
                                    total_issues += len(issues)
                                    if debug:
                                        console.print(f"[yellow]Section {section.section} issues:[/yellow]")
                                        for issue in issues:
                                            console.print(f"  [red]{issue}[/red]")
            
            if total_issues == 0:
                console.print("[green]✓ All structures validated successfully[/green]")
            else:
                console.print(f"[yellow]⚠ Found {total_issues} structural issues[/yellow]")
        
        # Save normalized hierarchy
        output_file.parent.mkdir(parents=True, exist_ok=True)
        
        with open(output_file, 'wb') as f:
            # Use model_dump with mode='json' to handle special types like HttpUrl
            data = normalized_hierarchy.model_dump(mode='json')
            f.write(orjson.dumps(data, option=orjson.OPT_INDENT_2))
        
        console.print(f"[bold green]Normalized hierarchy saved to {output_file}[/bold green]")
        
        # Print summary stats
        total_sections = sum(len(c.sections) for t in normalized_hierarchy.titles for c in t.chapters)
        total_subsections = 0
        max_depth = 0
        
        for title in normalized_hierarchy.titles:
            for chapter in title.chapters:
                for section in chapter.sections:
                    if isinstance(section, NormalizedSection):
                        for subsection in section.text.subsections:
                            count, depth = _count_subsections(subsection)
                            total_subsections += count
                            max_depth = max(max_depth, depth)
        
        console.print(f"[green]Summary:[/green]")
        console.print(f"  Total sections: {total_sections}")
        console.print(f"  Total subsections: {total_subsections}")
        console.print(f"  Maximum depth: {max_depth}")
        
    except KeyboardInterrupt:
        console.print("\n[yellow]Normalization interrupted by user[/yellow]")
        sys.exit(1)
    except Exception as e:
        console.print(f"\n[red]Normalization failed: {e}[/red]")
        if debug:
            import traceback
            traceback.print_exc()
        sys.exit(1)


def _count_subsections(subsection: SubSection) -> Tuple[int, int]:
    """Count total subsections and maximum depth."""
    
    count = 1  # Count this subsection
    max_depth = 1
    
    for sub in subsection.subsections:
        sub_count, sub_depth = _count_subsections(sub)
        count += sub_count
        max_depth = max(max_depth, sub_depth + 1)
    
    return count, max_depth


if __name__ == "__main__":
    app()