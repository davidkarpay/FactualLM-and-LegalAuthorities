#!/usr/bin/env python3
"""
Parser for Florida and United States Constitutions.

Extracts structured content from both constitutions, preserving their
hierarchical organization (articles, sections, amendments) for FAISS indexing
and legal search integration.
"""

import json
import re
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass, asdict
from datetime import datetime
import requests
from bs4 import BeautifulSoup


@dataclass
class ConstitutionalProvision:
    """Represents a constitutional provision (article, section, or amendment)."""
    constitution: str           # "florida" or "us"
    article_num: Optional[str]  # e.g., "I", "II", "III" or None for amendments
    article_title: str          # e.g., "Declaration of Rights"
    section_num: Optional[str]  # e.g., "1", "2", "3"
    section_title: Optional[str]  # Section heading if available
    amendment_num: Optional[int]  # For US amendments (1-27)
    full_text: str              # Complete text of the provision
    provision_type: str         # "preamble", "article", "section", "amendment"
    ratification_date: Optional[str]  # For amendments
    cross_references: List[str]  # References to other provisions/laws
    citation: str               # Standard legal citation


class ConstitutionParser:
    """Base parser for constitutional documents."""
    
    def __init__(self, output_dir: Path):
        self.output_dir = output_dir
        self.output_dir.mkdir(exist_ok=True, parents=True)
        
        # Common patterns
        self.article_pattern = re.compile(r'ARTICLE\s+([IVX]+)[\s\.\-]+(.+?)(?=\n|$)', re.IGNORECASE)
        self.section_pattern = re.compile(r'SECTION\s+(\d+)[\.\s]+(.+?)(?=\n|$)', re.IGNORECASE)
        self.amendment_pattern = re.compile(r'Amendment\s+([IVX]+|\d+)', re.IGNORECASE)
        
    def clean_text(self, text: str) -> str:
        """Clean and normalize text."""
        # Remove excessive whitespace
        text = re.sub(r'\s+', ' ', text)
        # Remove page numbers and headers
        text = re.sub(r'Page \d+', '', text)
        text = re.sub(r'\[Page \d+\]', '', text)
        # Fix common OCR issues
        text = text.replace('­', '-')  # soft hyphens
        text = text.strip()
        return text


class FloridaConstitutionParser(ConstitutionParser):
    """Parser for Florida Constitution."""
    
    def __init__(self, output_dir: Path):
        super().__init__(output_dir)
        self.constitution_name = "florida"
        self.base_url = "https://www.flsenate.gov/laws/constitution"
        
    def fetch_constitution(self) -> str:
        """Fetch Florida Constitution from official website."""
        print(f"Fetching Florida Constitution from {self.base_url}")
        
        try:
            response = requests.get(self.base_url, timeout=30)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.text, 'html.parser')
            
            # Extract main content area
            content_area = soup.find('div', class_='content') or soup.find('main') or soup.find('body')
            
            if content_area:
                text = content_area.get_text(separator='\n', strip=True)
            else:
                text = soup.get_text(separator='\n', strip=True)
            
            # Save raw content
            raw_file = self.output_dir / "florida_constitution_raw.txt"
            with open(raw_file, 'w', encoding='utf-8') as f:
                f.write(text)
            
            print(f"Saved raw Florida Constitution ({len(text)} characters)")
            return text
            
        except Exception as e:
            print(f"Error fetching Florida Constitution: {e}")
            return ""
    
    def parse_constitution(self, text: str) -> List[ConstitutionalProvision]:
        """Parse Florida Constitution into structured provisions."""
        provisions = []
        
        # Parse preamble if present
        preamble_match = re.search(r'PREAMBLE(.*?)(?=ARTICLE)', text, re.IGNORECASE | re.DOTALL)
        if preamble_match:
            preamble_text = self.clean_text(preamble_match.group(1))
            if preamble_text:
                provisions.append(ConstitutionalProvision(
                    constitution=self.constitution_name,
                    article_num=None,
                    article_title="Preamble",
                    section_num=None,
                    section_title=None,
                    amendment_num=None,
                    full_text=preamble_text,
                    provision_type="preamble",
                    ratification_date=None,
                    cross_references=[],
                    citation="Fla. Const. Preamble"
                ))
        
        # Florida Constitution Articles
        articles_info = {
            "I": "Declaration of Rights",
            "II": "General Provisions", 
            "III": "Legislature",
            "IV": "Executive",
            "V": "Judiciary",
            "VI": "Suffrage and Elections",
            "VII": "Finance and Taxation",
            "VIII": "Local Government",
            "IX": "Education",
            "X": "Miscellaneous",
            "XI": "Amendments",
            "XII": "Schedule"
        }
        
        # Split by articles
        article_splits = re.split(r'(ARTICLE\s+[IVX]+[\s\.\-]+[^\n]+)', text, flags=re.IGNORECASE)
        
        for i in range(1, len(article_splits), 2):
            if i+1 < len(article_splits):
                header = article_splits[i]
                content = article_splits[i+1]
                
                # Extract article number and title
                article_match = self.article_pattern.search(header)
                if article_match:
                    article_num = article_match.group(1).upper()
                    article_title = articles_info.get(article_num, article_match.group(2).strip())
                    
                    # Parse sections within the article
                    sections = self._parse_sections(content, article_num, article_title)
                    provisions.extend(sections)
        
        return provisions
    
    def _parse_sections(self, article_text: str, article_num: str, article_title: str) -> List[ConstitutionalProvision]:
        """Parse sections within an article."""
        provisions = []
        
        # Split by sections
        section_splits = re.split(r'(SECTION\s+\d+[\.\s]+[^\n]*)', article_text, flags=re.IGNORECASE)
        
        # Add article-level provision if there's content before first section
        if len(section_splits) > 0 and section_splits[0].strip():
            intro_text = self.clean_text(section_splits[0])
            if len(intro_text) > 50:  # Only if substantial content
                provisions.append(ConstitutionalProvision(
                    constitution=self.constitution_name,
                    article_num=article_num,
                    article_title=article_title,
                    section_num=None,
                    section_title=None,
                    amendment_num=None,
                    full_text=intro_text,
                    provision_type="article",
                    ratification_date=None,
                    cross_references=self._extract_cross_references(intro_text),
                    citation=f"Fla. Const. art. {article_num}"
                ))
        
        # Parse individual sections
        for i in range(1, len(section_splits), 2):
            if i+1 < len(section_splits):
                header = section_splits[i]
                content = section_splits[i+1] if i+1 < len(section_splits) else ""
                
                section_match = self.section_pattern.search(header)
                if section_match:
                    section_num = section_match.group(1)
                    section_title = self.clean_text(section_match.group(2))
                    
                    # Get content until next section or end
                    section_text = self.clean_text(content)
                    
                    if section_text:
                        provisions.append(ConstitutionalProvision(
                            constitution=self.constitution_name,
                            article_num=article_num,
                            article_title=article_title,
                            section_num=section_num,
                            section_title=section_title,
                            amendment_num=None,
                            full_text=section_text,
                            provision_type="section",
                            ratification_date=None,
                            cross_references=self._extract_cross_references(section_text),
                            citation=f"Fla. Const. art. {article_num}, § {section_num}"
                        ))
        
        return provisions
    
    def _extract_cross_references(self, text: str) -> List[str]:
        """Extract cross-references to other legal provisions."""
        references = []
        
        # Florida statute references
        statute_refs = re.findall(r'(?:section|§)\s*(\d+\.\d+)', text, re.IGNORECASE)
        references.extend([f"Fla. Stat. § {ref}" for ref in statute_refs])
        
        # Constitutional references
        const_refs = re.findall(r'Article\s+([IVX]+),?\s+Section\s+(\d+)', text, re.IGNORECASE)
        references.extend([f"Fla. Const. art. {art}, § {sec}" for art, sec in const_refs])
        
        return list(set(references))  # Remove duplicates


class USConstitutionParser(ConstitutionParser):
    """Parser for United States Constitution."""
    
    def __init__(self, output_dir: Path):
        super().__init__(output_dir)
        self.constitution_name = "us"
        self.base_url = "https://www.senate.gov/about/origins-foundations/senate-and-constitution/constitution.htm"
        
    def fetch_constitution(self) -> str:
        """Fetch U.S. Constitution from official website."""
        print(f"Fetching U.S. Constitution from {self.base_url}")
        
        try:
            response = requests.get(self.base_url, timeout=30)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.text, 'html.parser')
            
            # Extract main content
            content_area = soup.find('div', class_='content') or soup.find('main') or soup.find('body')
            
            if content_area:
                text = content_area.get_text(separator='\n', strip=True)
            else:
                text = soup.get_text(separator='\n', strip=True)
            
            # Save raw content
            raw_file = self.output_dir / "us_constitution_raw.txt"
            with open(raw_file, 'w', encoding='utf-8') as f:
                f.write(text)
            
            print(f"Saved raw U.S. Constitution ({len(text)} characters)")
            return text
            
        except Exception as e:
            print(f"Error fetching U.S. Constitution: {e}")
            return ""
    
    def parse_constitution(self, text: str) -> List[ConstitutionalProvision]:
        """Parse U.S. Constitution into structured provisions."""
        provisions = []
        
        # Parse preamble
        preamble_match = re.search(r'We the People.*?establish this Constitution', text, re.IGNORECASE | re.DOTALL)
        if preamble_match:
            preamble_text = self.clean_text(preamble_match.group(0))
            provisions.append(ConstitutionalProvision(
                constitution=self.constitution_name,
                article_num=None,
                article_title="Preamble",
                section_num=None,
                section_title=None,
                amendment_num=None,
                full_text=preamble_text,
                provision_type="preamble",
                ratification_date="September 17, 1787",
                cross_references=[],
                citation="U.S. Const. Preamble"
            ))
        
        # U.S. Constitution Articles
        articles_info = {
            "I": "Legislative Branch",
            "II": "Executive Branch",
            "III": "Judicial Branch",
            "IV": "Relations Between States",
            "V": "Amendment Process",
            "VI": "Federal Power",
            "VII": "Ratification"
        }
        
        # Parse articles
        article_splits = re.split(r'(Article\s+[IVX]+\.?)', text, flags=re.IGNORECASE)
        
        for i in range(1, len(article_splits), 2):
            if i+1 < len(article_splits):
                header = article_splits[i]
                content = article_splits[i+1]
                
                # Stop at amendments section
                if 'Amendment' in content[:100]:
                    amendments_text = content
                    content = content[:content.index('Amendment')]
                
                article_match = re.search(r'Article\s+([IVX]+)', header, re.IGNORECASE)
                if article_match:
                    article_num = article_match.group(1).upper()
                    article_title = articles_info.get(article_num, f"Article {article_num}")
                    
                    # Parse sections
                    sections = self._parse_sections(content, article_num, article_title)
                    provisions.extend(sections)
        
        # Parse amendments
        amendments = self._parse_amendments(text)
        provisions.extend(amendments)
        
        return provisions
    
    def _parse_amendments(self, text: str) -> List[ConstitutionalProvision]:
        """Parse constitutional amendments."""
        provisions = []
        
        # Key amendment dates
        amendment_dates = {
            1: "December 15, 1791",  # Bill of Rights
            2: "December 15, 1791",
            3: "December 15, 1791",
            4: "December 15, 1791",
            5: "December 15, 1791",
            6: "December 15, 1791",
            7: "December 15, 1791",
            8: "December 15, 1791",
            9: "December 15, 1791",
            10: "December 15, 1791",
            11: "February 7, 1795",
            12: "June 15, 1804",
            13: "December 6, 1865",
            14: "July 9, 1868",
            15: "February 3, 1870",
            16: "February 3, 1913",
            17: "April 8, 1913",
            18: "January 16, 1919",
            19: "August 18, 1920",
            20: "January 23, 1933",
            21: "December 5, 1933",
            22: "February 27, 1951",
            23: "March 29, 1961",
            24: "January 23, 1964",
            25: "February 10, 1967",
            26: "July 1, 1971",
            27: "May 7, 1992"
        }
        
        # Find and parse each amendment
        amendment_pattern = re.compile(r'Amendment\s+([IVX]+|\d+)(.*?)(?=Amendment\s+[IVX]+|\d+|$)', 
                                      re.IGNORECASE | re.DOTALL)
        
        for match in amendment_pattern.finditer(text):
            amendment_num_str = match.group(1)
            amendment_text = self.clean_text(match.group(2))
            
            # Convert roman numerals to integers
            if amendment_num_str.isdigit():
                amendment_num = int(amendment_num_str)
            else:
                amendment_num = self._roman_to_int(amendment_num_str)
            
            if amendment_num and amendment_text:
                provisions.append(ConstitutionalProvision(
                    constitution=self.constitution_name,
                    article_num=None,
                    article_title=f"Amendment {amendment_num}",
                    section_num=None,
                    section_title=self._get_amendment_title(amendment_num),
                    amendment_num=amendment_num,
                    full_text=amendment_text,
                    provision_type="amendment",
                    ratification_date=amendment_dates.get(amendment_num),
                    cross_references=self._extract_cross_references(amendment_text),
                    citation=f"U.S. Const. amend. {amendment_num}"
                ))
        
        return provisions
    
    def _extract_cross_references(self, text: str) -> List[str]:
        """Extract cross-references to other legal provisions."""
        references = []
        
        # U.S. Code references
        usc_refs = re.findall(r'(\d+)\s+U\.?S\.?C\.?\s+§?\s*(\d+)', text, re.IGNORECASE)
        references.extend([f"{title} U.S.C. § {section}" for title, section in usc_refs])
        
        # Constitutional references
        const_refs = re.findall(r'Article\s+([IVX]+),?\s+Section\s+(\d+)', text, re.IGNORECASE)
        references.extend([f"U.S. Const. art. {art}, § {sec}" for art, sec in const_refs])
        
        # Amendment references
        amend_refs = re.findall(r'(?:(?:the\s+)?(\w+)\s+)?Amendment', text, re.IGNORECASE)
        for ref in amend_refs:
            if ref and ref.lower() not in ['the', 'this', 'an', 'any']:
                references.append(f"U.S. Const. amend. {ref}")
        
        return list(set(references))  # Remove duplicates
    
    def _parse_sections(self, article_text: str, article_num: str, article_title: str) -> List[ConstitutionalProvision]:
        """Parse sections within an article."""
        provisions = []
        
        # Split by sections
        section_pattern = re.compile(r'Section\s+(\d+)\.', re.IGNORECASE)
        section_splits = re.split(r'(Section\s+\d+\.)', article_text, flags=re.IGNORECASE)
        
        # Add article-level provision if there's intro content
        if len(section_splits) > 0 and section_splits[0].strip():
            intro_text = self.clean_text(section_splits[0])
            if len(intro_text) > 50:
                provisions.append(ConstitutionalProvision(
                    constitution=self.constitution_name,
                    article_num=article_num,
                    article_title=article_title,
                    section_num=None,
                    section_title=None,
                    amendment_num=None,
                    full_text=intro_text,
                    provision_type="article",
                    ratification_date="September 17, 1787",
                    cross_references=[],
                    citation=f"U.S. Const. art. {article_num}"
                ))
        
        # Parse individual sections
        for i in range(1, len(section_splits), 2):
            if i+1 < len(section_splits):
                header = section_splits[i]
                content = section_splits[i+1] if i+1 < len(section_splits) else ""
                
                section_match = section_pattern.search(header)
                if section_match:
                    section_num = section_match.group(1)
                    section_text = self.clean_text(content)
                    
                    if section_text:
                        provisions.append(ConstitutionalProvision(
                            constitution=self.constitution_name,
                            article_num=article_num,
                            article_title=article_title,
                            section_num=section_num,
                            section_title=None,
                            amendment_num=None,
                            full_text=section_text,
                            provision_type="section",
                            ratification_date="September 17, 1787",
                            cross_references=self._extract_cross_references(section_text),
                            citation=f"U.S. Const. art. {article_num}, § {section_num}"
                        ))
        
        return provisions
    
    def _roman_to_int(self, roman: str) -> int:
        """Convert roman numeral to integer."""
        values = {'I': 1, 'V': 5, 'X': 10, 'L': 50, 'C': 100, 'D': 500, 'M': 1000}
        total = 0
        prev = 0
        
        for char in reversed(roman.upper()):
            if char in values:
                val = values[char]
                if val < prev:
                    total -= val
                else:
                    total += val
                prev = val
        
        return total
    
    def _get_amendment_title(self, amendment_num: int) -> str:
        """Get descriptive title for amendment."""
        titles = {
            1: "Freedom of Religion, Speech, Press, Assembly, and Petition",
            2: "Right to Bear Arms",
            3: "Quartering of Soldiers",
            4: "Search and Seizure",
            5: "Rights of the Accused",
            6: "Right to Speedy Trial",
            7: "Right to Trial by Jury",
            8: "Cruel and Unusual Punishment",
            9: "Rights Retained by People",
            10: "Powers Reserved to States",
            13: "Abolition of Slavery",
            14: "Citizenship and Equal Protection",
            15: "Right to Vote",
            19: "Women's Suffrage",
            22: "Presidential Term Limits",
            26: "Voting Age"
        }
        return titles.get(amendment_num, "")


def main():
    """Main function to parse both constitutions."""
    base_dir = Path("/Users/davidluciankarpay/Projects/Legal Authorities")
    output_dir = base_dir / "data" / "constitutions" / "raw"
    output_dir.mkdir(exist_ok=True, parents=True)
    
    parsed_dir = base_dir / "data" / "constitutions" / "parsed"
    parsed_dir.mkdir(exist_ok=True, parents=True)
    
    print("=" * 60)
    print("CONSTITUTIONAL DOCUMENT PARSER")
    print("=" * 60)
    
    all_provisions = []
    
    # Parse Florida Constitution
    print("\n1. Processing Florida Constitution...")
    fl_parser = FloridaConstitutionParser(output_dir)
    fl_text = fl_parser.fetch_constitution()
    
    if fl_text:
        fl_provisions = fl_parser.parse_constitution(fl_text)
        print(f"   Parsed {len(fl_provisions)} Florida constitutional provisions")
        all_provisions.extend(fl_provisions)
        
        # Save parsed data
        fl_parsed_file = parsed_dir / "florida_constitution_parsed.json"
        with open(fl_parsed_file, 'w', encoding='utf-8') as f:
            json.dump([asdict(p) for p in fl_provisions], f, indent=2, ensure_ascii=False)
        print(f"   Saved to {fl_parsed_file}")
    
    # Parse U.S. Constitution
    print("\n2. Processing U.S. Constitution...")
    us_parser = USConstitutionParser(output_dir)
    us_text = us_parser.fetch_constitution()
    
    if us_text:
        us_provisions = us_parser.parse_constitution(us_text)
        print(f"   Parsed {len(us_provisions)} U.S. constitutional provisions")
        all_provisions.extend(us_provisions)
        
        # Save parsed data
        us_parsed_file = parsed_dir / "us_constitution_parsed.json"
        with open(us_parsed_file, 'w', encoding='utf-8') as f:
            json.dump([asdict(p) for p in us_provisions], f, indent=2, ensure_ascii=False)
        print(f"   Saved to {us_parsed_file}")
    
    # Summary
    print("\n" + "=" * 60)
    print("PARSING COMPLETE")
    print(f"Total provisions parsed: {len(all_provisions)}")
    print(f"  - Florida: {len([p for p in all_provisions if p.constitution == 'florida'])}")
    print(f"  - U.S.: {len([p for p in all_provisions if p.constitution == 'us'])}")
    print("=" * 60)
    
    return all_provisions


if __name__ == "__main__":
    main()